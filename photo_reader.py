import os
from pathlib import Path
from PIL import Image, ImageOps
try:
    import pillow_heif
    pillow_heif.register_heif_opener()
except Exception:
    pass

SUPPORTED_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.heic', '.webp'}

def get_photos(upload_dir: str) -> list[str]:
    """
    Recursively scans the upload directory for supported image files.
    """
    photo_paths = []
    base_path = Path(upload_dir)
    if not base_path.exists():
        os.makedirs(upload_dir, exist_ok=True)
        return []

    for file_path in base_path.rglob('*'):
        if file_path.is_file() and file_path.suffix.lower() in SUPPORTED_EXTENSIONS:
            photo_paths.append(str(file_path))
    
    return sorted(photo_paths)


def convert_heic_to_jpeg(photo_paths: list[str], output_dir: str = "output/images") -> dict:
    """
    Converts HEIC photos to JPEG for browser display.
    Returns a mapping of original_path -> web_display_path.
    JPEGs/PNGs are also copied to ensure consistent paths.
    Always applies EXIF orientation correction.
    Re-converts if the source file is newer than the output.
    """
    os.makedirs(output_dir, exist_ok=True)
    path_map = {}
    
    for path in photo_paths:
        filename = Path(path).stem + ".jpg"
        out_path = os.path.join(output_dir, filename)
        
        # Re-convert if source is newer than output (ensures rotation fixes apply)
        if os.path.exists(out_path):
            src_mtime = os.path.getmtime(path)
            out_mtime = os.path.getmtime(out_path)
            if out_mtime >= src_mtime:
                path_map[path] = out_path
                continue
        
        try:
            with Image.open(path) as img:
                # Apply EXIF orientation tag to fix rotated photos
                img = ImageOps.exif_transpose(img)
                rgb_img = img.convert('RGB')
                # Resize for web/print — max 2400px on longest side (good for print)
                max_dim = 2400
                if max(rgb_img.size) > max_dim:
                    ratio = max_dim / max(rgb_img.size)
                    new_size = (int(rgb_img.width * ratio), int(rgb_img.height * ratio))
                    rgb_img = rgb_img.resize(new_size, Image.LANCZOS)
                
                rgb_img.save(out_path, "JPEG", quality=92)
                path_map[path] = out_path
        except Exception as e:
            print(f"Failed to convert {path}: {e}")
            path_map[path] = path  # fallback to original
    
    return path_map
