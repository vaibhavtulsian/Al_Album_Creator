def test():
    safe_width = 7.25
    safe_height = 5.8
    ratios = [1.5, 0.6] # one landscape, one portrait
    total_ratio = sum(ratios)
    gap = 0.5
    h = (safe_width - gap) / total_ratio
    if h > safe_height:
        h = safe_height
    widths = [h * r for r in ratios]
    print(f"h={h}, widths={widths}")
test()
