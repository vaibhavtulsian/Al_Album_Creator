# AI Album Creator

An AI-powered tool that automatically organizes your photos into a beautifully laid-out photo album, exported as an editable PowerPoint (.pptx) file.

## What It Does

1. **Reads photos** from the `uploads/` folder (supports JPEG, PNG, HEIC)
2. **Extracts metadata** — timestamps, GPS coordinates, reverse geocoding
3. **Generates embeddings & captions** using CLIP and Gemini
4. **Clusters photos** by time, location, and visual similarity
5. **Arranges pages** with varied templates and layout scoring
6. **Generates captions** for each page using AI
7. **Exports** a polished `.pptx` album

## Setup

```bash
pip install -r requirements.txt
```

Set your Gemini API key:
```bash
export GEMINI_API_KEY="your-api-key"
```

## Usage

```bash
# Auto-generate title from photo locations
python main.py

# Custom title and subtitle
python main.py --title "Summer Vacation" --subtitle "Best Memories"

# Specify target page count
python main.py --pages 20
```

The generated album will be saved to `output/album.pptx`.

## Project Structure

| File | Purpose |
|------|---------|
| `main.py` | Entry point and pipeline orchestration |
| `photo_reader.py` | Photo discovery and HEIC → JPEG conversion |
| `metadata.py` | EXIF extraction and reverse geocoding |
| `embedding.py` | CLIP image embeddings |
| `captioning.py` | AI-powered image and page captioning |
| `clustering.py` | DBSCAN visual clustering |
| `arranger.py` | Page layout and event grouping |
| `pptx_generator.py` | PowerPoint album generation |
| `layout_scorer.py` | Template scoring and selection |
| `layout_tiebreak.py` | Gemini-based layout tiebreaking |
| `quiet_region.py` | Quiet region detection for text placement |
| `trove_geometry.json` | Page template definitions |

## Requirements

- Python 3.10+
- Gemini API key
