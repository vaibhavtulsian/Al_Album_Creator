import exifread
from datetime import datetime
from PIL import Image, ImageOps
import os
import time
try:
    import pillow_heif
    pillow_heif.register_heif_opener()
except ImportError:
    pass

# Cache for reverse geocoding results to avoid rate limits
_geocode_cache = {}


def _convert_to_degrees(value):
    """Convert GPS coordinate from EXIF rational format to decimal degrees."""
    d = float(value.values[0].num) / float(value.values[0].den)
    m = float(value.values[1].num) / float(value.values[1].den)
    s = float(value.values[2].num) / float(value.values[2].den)
    return d + (m / 60.0) + (s / 3600.0)


def _extract_gps(tags: dict) -> dict:
    """Extract GPS lat/lng from EXIF tags."""
    gps = {'latitude': None, 'longitude': None, 'location_name': None}
    
    try:
        if 'GPS GPSLatitude' in tags and 'GPS GPSLongitude' in tags:
            lat = _convert_to_degrees(tags['GPS GPSLatitude'])
            lng = _convert_to_degrees(tags['GPS GPSLongitude'])
            
            if str(tags.get('GPS GPSLatitudeRef', 'N')) == 'S':
                lat = -lat
            if str(tags.get('GPS GPSLongitudeRef', 'E')) == 'W':
                lng = -lng
            
            gps['latitude'] = lat
            gps['longitude'] = lng
    except Exception as e:
        pass
    
    return gps


def reverse_geocode_batch(photos_data: list, delay: float = 1.0):
    """
    Reverse geocode GPS coordinates to location names.
    Uses Nominatim (free, no API key) with caching and rate limiting.
    """
    try:
        from geopy.geocoders import Nominatim
        geolocator = Nominatim(user_agent="album_ai_smart_album")
    except ImportError:
        print("geopy not installed. Skipping reverse geocoding.")
        return
    
    for photo in photos_data:
        lat = photo['metadata'].get('latitude')
        lng = photo['metadata'].get('longitude')
        
        if lat is None or lng is None:
            continue
        
        # Round to ~100m precision for caching (3 decimal places)
        cache_key = (round(lat, 3), round(lng, 3))
        
        if cache_key in _geocode_cache:
            photo['metadata']['location_name'] = _geocode_cache[cache_key]
            continue
        
        try:
            location = geolocator.reverse(f"{lat}, {lng}", language='en', timeout=5)
            if location and location.raw:
                address = location.raw.get('address', {})
                # Try to get a meaningful place name
                name = (
                    address.get('tourism') or
                    address.get('historic') or
                    address.get('village') or
                    address.get('town') or
                    address.get('city') or
                    address.get('county') or
                    address.get('state') or
                    ''
                )
                photo['metadata']['location_name'] = name
                _geocode_cache[cache_key] = name
            time.sleep(delay)  # Rate limit
        except Exception as e:
            print(f"Geocoding failed for ({lat}, {lng}): {e}")
            _geocode_cache[cache_key] = ''


def extract_metadata(file_path: str) -> dict:
    """
    Extracts metadata from a photo: timestamp, dimensions, GPS coordinates,
    and image orientation (landscape/portrait/square).
    Falls back to file creation time if EXIF is missing.
    """
    metadata = {
        'timestamp': None,
        'width': None,
        'height': None,
        'orientation': 'landscape',  # landscape, portrait, or square
        'latitude': None,
        'longitude': None,
        'location_name': None
    }
    
    try:
        # Get basic image info
        with Image.open(file_path) as img:
            img = ImageOps.exif_transpose(img)
            metadata['width'], metadata['height'] = img.size
            ratio = img.width / img.height
            if ratio > 1.2:
                metadata['orientation'] = 'landscape'
            elif ratio < 0.8:
                metadata['orientation'] = 'portrait'
            else:
                metadata['orientation'] = 'square'
    except Exception as e:
        print(f"Error opening image {file_path} with PIL: {e}")

    try:
        with open(file_path, 'rb') as f:
            tags = exifread.process_file(f, details=False)
            
            # Common datetime tags in EXIF
            date_tags = ['EXIF DateTimeOriginal', 'Image DateTime', 'EXIF DateTimeDigitized']
            for tag in date_tags:
                if tag in tags:
                    date_str = str(tags[tag])
                    try:
                        # EXIF format is usually 'YYYY:MM:DD HH:MM:SS'
                        metadata['timestamp'] = datetime.strptime(date_str, '%Y:%m:%d %H:%M:%S')
                        break
                    except ValueError:
                        continue
            
            # Extract GPS
            gps = _extract_gps(tags)
            metadata['latitude'] = gps['latitude']
            metadata['longitude'] = gps['longitude']
            
    except Exception as e:
        pass  # Ignore minor EXIF read errors

    # Fallback to file modification time if no EXIF time is found
    if not metadata['timestamp']:
        try:
            mtime = os.path.getmtime(file_path)
            metadata['timestamp'] = datetime.fromtimestamp(mtime)
        except OSError:
            metadata['timestamp'] = datetime.now()

    return metadata
