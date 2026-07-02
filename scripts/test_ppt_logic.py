def _get_aspect_ratio(p): return p
def test():
    photos = [1.5, 0.6, 1.0, 1.2, 0.8] # dummy ratios
    count = len(photos)
    safe_left = 0.5
    safe_top = 0.5
    safe_width = 7.25
    safe_height = 5.8
    if count <= 3:
        rows_photos = [photos]
    elif count == 4:
        rows_photos = [photos[:2], photos[2:]]
    else: # 5 photos
        rows_photos = [photos[:3], photos[3:]]
        
    num_rows = len(rows_photos)
    gap = 0.3
    row_height_max = (safe_height - gap * (num_rows - 1)) / num_rows
    
    rows_data = []
    for row_photos in rows_photos:
        ratios = row_photos
        total_ratio = sum(ratios)
        total_gap = gap * (len(row_photos) - 1)
        
        h = (safe_width - total_gap) / total_ratio
        if h > row_height_max:
            h = row_height_max
            
        widths = [h * r for r in ratios]
        used_width = sum(widths) + total_gap
        rows_data.append({'h': h, 'widths': widths, 'used_width': used_width, 'photos': row_photos})
        
    total_h = sum(r['h'] for r in rows_data) + gap * (num_rows - 1)
    start_top = safe_top + (safe_height - total_h) / 2
    
    current_top = start_top
    for r_data in rows_data:
        current_left = safe_left + (safe_width - r_data['used_width']) / 2
        for idx, photo in enumerate(r_data['photos']):
            print(f"PIC {photo}: left={current_left:.2f}, top={current_top:.2f}, w={r_data['widths'][idx]:.2f}, h={r_data['h']:.2f}")
            current_left += r_data['widths'][idx] + gap
        current_top += r_data['h'] + gap
test()
