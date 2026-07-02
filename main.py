import os
import pickle
import numpy as np
import argparse
import shutil
from tqdm import tqdm
from photo_reader import get_photos, convert_heic_to_jpeg
from metadata import extract_metadata, reverse_geocode_batch
from embedding import ImageEmbedder
from captioning import ImageCaptioner, generate_page_caption, infer_album_context, generate_page_caption_ctx
from clustering import cluster_embeddings_dbscan
from arranger import create_album_layout, _split_events
from pptx_generator import generate_pptx_album
from layout_tiebreak import make_gemini_tiebreaker

UPLOAD_DIR = 'uploads'
CACHE_FILE = 'cache.pkl'
OUTPUT_DIR = 'output'

# Album configuration — customize per customer
# Default values provided here, but can be overridden via command-line arguments.

def main():
    parser = argparse.ArgumentParser(description="Smart Photo Album Generator (requires GEMINI_API_KEY env var)")
    parser.add_argument("--title", type=str, default="auto", help="Album title (default: auto-generates based on location)")
    parser.add_argument("--subtitle", type=str, default="Memories & Us", help="Album subtitle")
    parser.add_argument("--pages", type=int, default=0, help="Target number of pages (approximate)")
    args = parser.parse_args()

    ALBUM_SUBTITLE = args.subtitle

    print(f"Starting Smart Photo Album Generator...")
    print(f"Scanning for photos in '{UPLOAD_DIR}'...")
    
    photo_paths = get_photos(UPLOAD_DIR)
    
    # Filter out non-photo files (like the map PNG)
    map_image = None
    actual_photos = []
    for p in photo_paths:
        basename = os.path.basename(p).lower()
        if 'map' in basename:
            map_image = p
        else:
            actual_photos.append(p)
    
    photo_paths = actual_photos
    print(f"Found {len(photo_paths)} photos.")
    if map_image:
        print(f"Found journey map: {os.path.basename(map_image)}")

    # Step 1: Convert HEIC to JPEG for display
    print("Converting images to JPEG for display...")
    path_map = convert_heic_to_jpeg(photo_paths, os.path.join(OUTPUT_DIR, "images"))
    
    # Also convert map if it exists
    map_display_path = None
    if map_image:
        map_map = convert_heic_to_jpeg([map_image], os.path.join(OUTPUT_DIR, "images"))
        map_display_path = map_map.get(map_image, map_image)

    # Load cache if exists
    if os.path.exists(CACHE_FILE):
        with open(CACHE_FILE, 'rb') as f:
            photos_data = pickle.load(f)
        print("Loaded data from cache.")
    else:
        photos_data = []

    # Get current sizes to validate cache
    current_photo_info = {p: os.path.getsize(p) for p in photo_paths}

    # Prune stale cache entries (photos that no longer exist on disk or size changed)
    photos_data = [p for p in photos_data if p['path'] in current_photo_info and p.get('file_size') == current_photo_info[p['path']]]

    # Identify paths that need (re)processing
    failed_paths = {p['path'] for p in photos_data if p['embedding'] is None}
    cached_paths = {p['path'] for p in photos_data}
    
    paths_to_process = [p for p in photo_paths if p not in cached_paths or p in failed_paths]
    
    # Remove failed entries from cache so they get re-added fresh
    if failed_paths:
        photos_data = [p for p in photos_data if p['embedding'] is not None]
    
    if paths_to_process:
        print("Initializing AI models...")
        embedder = ImageEmbedder()
        captioner = ImageCaptioner()

        print(f"Processing {len(paths_to_process)} photos (metadata, embeddings, captions)...")
        for path in tqdm(paths_to_process):
            # 1. Extract Metadata (including GPS)
            metadata = extract_metadata(path)
            
            # 2. Extract Embedding (Visual features via CLIP)
            embedding = embedder.get_embedding(path)
            
            # 3. Generate raw BLIP caption and detect visual rotation
            caption_data = captioner.generate_caption(path)
            if isinstance(caption_data, dict):
                caption = caption_data.get('caption', '')
                rotation = caption_data.get('rotation', 0)
            else:
                caption = caption_data
                rotation = 0

            display_path = path_map.get(path, path)
            
            # Apply visual rotation correction if Gemini detected it
            if rotation in [90, 180, 270] and display_path.endswith('.jpg'):
                try:
                    from PIL import Image
                    with Image.open(display_path) as img:
                        # PIL rotate is counter-clockwise, so negate the clockwise rotation
                        img = img.rotate(-rotation, expand=True)
                        img.save(display_path)
                    print(f"Corrected visual rotation for {os.path.basename(path)} by {rotation} degrees")
                except Exception as e:
                    print(f"Failed to apply rotation correction to {display_path}: {e}")
            
            photos_data.append({
                'path': path,
                'display_path': display_path,
                'metadata': metadata,
                'embedding': embedding,
                'caption': caption,
                'file_size': current_photo_info[path],
            })

        # Save to cache
        with open(CACHE_FILE, 'wb') as f:
            pickle.dump(photos_data, f)
    else:
        # Update display paths for cached entries
        for p in photos_data:
            p['display_path'] = path_map.get(p['path'], p['path'])

    # Filter out photos with failed embeddings
    valid_photos = [p for p in photos_data if p['embedding'] is not None]
    
    if not valid_photos:
        print("No valid photos to process.")
        return

    # Sort photos chronologically
    print("Sorting chronologically...")
    valid_photos.sort(key=lambda x: x['metadata']['timestamp'])

    # Reverse geocode GPS to location names
    print("Reverse geocoding GPS coordinates to location names...")
    reverse_geocode_batch(valid_photos, delay=1.0)

    # Determine primary location for auto-title
    locations_count = {}
    for p in valid_photos:
        loc = p['metadata'].get('location_name', '')
        if loc:
            locations_count[loc] = locations_count.get(loc, 0) + 1
            
    primary_location = max(locations_count, key=locations_count.get) if locations_count else ""
    
    if args.title.lower() == "auto":
        ALBUM_TITLE = f"Our Trip to {primary_location}" if primary_location else "Our Memorable Journey"
    else:
        ALBUM_TITLE = args.title

    # 1. Event Grouping (Time + GPS)
    print("Grouping photos by time and location before clustering...")
    events = _split_events(valid_photos, hours=4)

    # 2. Semantic Clustering (within each event)
    print("Clustering visually within each event...")
    global_cluster_counter = 0
    
    for event_id, event_photos in enumerate(events):
        if len(event_photos) < 2:
            for p in event_photos:
                p['event_id'] = event_id
                p['sub_event_id'] = -1
            continue
            
        embeddings_matrix = np.array([p['embedding'] for p in event_photos])
        labels = cluster_embeddings_dbscan(embeddings_matrix, eps=0.85, min_samples=2)
        
        for p, label in zip(event_photos, labels):
            p['event_id'] = event_id
            p['sub_event_id'] = int(label)

    print("Exporting clustered photos into separate folders...")
    clusters_dir = os.path.join(OUTPUT_DIR, "clusters")
    os.makedirs(clusters_dir, exist_ok=True)
    for photo in valid_photos:
        event_id = photo.get('event_id', -1)
        sub_event_id = photo.get('sub_event_id', -1)
        cluster_folder = os.path.join(clusters_dir, f"event_{event_id}_sub_{sub_event_id}")
        os.makedirs(cluster_folder, exist_ok=True)
        filename = os.path.basename(photo['display_path'])
        try:
            shutil.copy2(photo['display_path'], os.path.join(cluster_folder, filename))
        except Exception as e:
            print(f"Failed to copy {filename} to cluster folder: {e}")

    # Arrangement — create book pages
    print("Creating book layout with varied page templates...")
    album_pages = create_album_layout(valid_photos, time_threshold_hours=4, target_pages=args.pages)

    # Generate per-page captions
    print("Generating page captions...")
    all_caps = [p.get('caption','') for pg in album_pages for p in pg['photos']]
    all_locs = [pg.get('location','') for pg in album_pages]
    album_context = infer_album_context(all_caps, all_locs)
    
    prior = []
    for page in album_pages:
        captions = [p.get('caption', '') for p in page['photos']]
        location = page.get('location', '')
        page['page_caption'] = generate_page_caption_ctx(
            captions, location_name=location,
            album_context=album_context, prior_pages=prior)
        prior.append(page['page_caption'])
        # (Removed HTML-specific relative path modifications)
    # Detect album date range
    timestamps = [p['metadata']['timestamp'] for p in valid_photos if p['metadata'].get('timestamp')]
    if timestamps:
        start = min(timestamps).strftime('%B %Y')
        album_date = start
    else:
        album_date = ""

    # Output Generation
    print("Generating editable PowerPoint (.pptx) album...")
    pptx_path = os.path.join(OUTPUT_DIR, "album.pptx")
    
    tiebreaker = make_gemini_tiebreaker()

    generate_pptx_album(
        album_pages, 
        pptx_path,
        album_title=ALBUM_TITLE,
        album_subtitle=ALBUM_SUBTITLE,
        album_date=album_date,
        gemini_tiebreak=tiebreaker
    )
    print(f"PowerPoint album saved to: {pptx_path}")



if __name__ == "__main__":
    main()
