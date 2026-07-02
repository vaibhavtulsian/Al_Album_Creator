import os
import time
import io
from PIL import Image, ImageOps
import pillow_heif

try:
    pillow_heif.register_heif_opener()
except Exception:
    pass

try:
    from google import genai
    from google.genai import types
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False
    print("WARNING: google-genai not installed. Run: pip install google-genai")

# Delay between API requests to stay within free tier rate limits
# Free tier: 15 requests/min for gemini-1.5-flash => 1 request every ~4 seconds is safe
REQUEST_DELAY = 4.0


class ImageCaptioner:
    def __init__(self):
        print("Initializing Google Gemini API for Vision...")
        self.api_key = os.environ.get("GEMINI_API_KEY")
        if not self.api_key:
            print("WARNING: GEMINI_API_KEY not found in environment variables. Captioning will fail.")
        
        if GENAI_AVAILABLE and self.api_key:
            self.client = genai.Client(api_key=self.api_key)
        else:
            self.client = None
        self.consecutive_failures = 0  # track API failures to abort early

    def _load_image(self, image_path):
        """Load and resize image, returning a PIL Image object."""
        img = Image.open(image_path)
        img = ImageOps.exif_transpose(img)
        img = img.convert('RGB')
        img.thumbnail((1024, 1024))
        return img

    def generate_caption(self, image_path: str) -> dict:
        """Generate a descriptive caption and detect visual rotation using Gemini Vision."""
        if not self.client:
            return {'caption': '', 'rotation': 0}

        for attempt in range(3):
            try:
                img = self._load_image(image_path)

                prompt = (
                    "Look at this photo carefully. Do two things:\n"
                    "1. Write a single concise sentence describing the main subjects, setting, and mood.\n"
                    "2. Determine if the image needs to be rotated to appear upright based on how people/objects look. "
                    "Return the clockwise degrees needed: 0, 90, 180, or 270.\n\n"
                    "Format your response EXACTLY like this:\n"
                    "Caption: <your caption here>\n"
                    "Rotation: <0 or 90 or 180 or 270>"
                )

                response = self.client.models.generate_content(
                    model="gemini-3.1-flash-lite",
                    contents=[prompt, img],
                )

                text = response.text.strip()
                caption = ""
                rotation = 0

                for line in text.split('\n'):
                    line = line.strip()
                    if line.startswith("Caption:"):
                        caption = line.replace("Caption:", "").strip()
                    elif line.startswith("Rotation:"):
                        try:
                            rotation = int(line.replace("Rotation:", "").strip())
                        except ValueError:
                            rotation = 0

                if not caption:
                    caption = text

                self.consecutive_failures = 0  # reset on success
                time.sleep(REQUEST_DELAY)
                return {'caption': caption, 'rotation': rotation}

            except Exception as e:
                err_str = str(e)
                if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                    import re
                    wait = 15  # default wait
                    match = re.search(r'retry in ([\.\d]+)s', err_str)
                    if match:
                        wait = float(match.group(1)) + 1
                    wait = min(wait, 30)  # never wait more than 30s
                    print(f"Rate limited. Waiting {wait:.0f}s before retry ({attempt+1}/3)...")
                    time.sleep(wait)
                    continue
                # Non-rate-limit error — fail immediately
                print(f"Failed to generate caption for {image_path}: {e}")
                self.consecutive_failures += 1
                if self.consecutive_failures >= 3:
                    print("\n⚠️  3 consecutive API failures. Disabling captioning for remaining photos.")
                    print("   Check your GEMINI_API_KEY or visit https://aistudio.google.com/apikey\n")
                    self.client = None
                return {'caption': '', 'rotation': 0}

        # All retries exhausted
        print(f"Captioning failed after retries for {image_path}. Skipping.")
        self.consecutive_failures += 1
        if self.consecutive_failures >= 3:
            print("\n⚠️  3 consecutive API failures. Disabling captioning for remaining photos.")
            print("   Check your GEMINI_API_KEY or visit https://aistudio.google.com/apikey\n")
            self.client = None
        return {'caption': '', 'rotation': 0}


def generate_page_caption(captions: list, location_name: str = None) -> dict:
    """
    Generate a poetic title + subtitle for a page using Gemini.
    """
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key or not GENAI_AVAILABLE:
        return {
            'title': "A Moment in Time",
            'subtitle': "Some moments are too beautiful to forget."
        }

    try:
        client = genai.Client(api_key=api_key)

        context = "Here are descriptions of photos placed together on a single page of a photo album:\n"
        for cap in captions:
            if cap:
                context += f"- {cap}\n"

        if location_name and location_name.strip():
            context += f"\nLocation: {location_name}\n"

        prompt = (
            f"{context}\n"
            "Generate a poetic, evocative title (1-4 words) and a single beautiful subtitle sentence for this album page.\n\n"
            "Format EXACTLY like this:\n"
            "Title: <title here>\n"
            "Subtitle: <subtitle here>"
        )

        for attempt in range(4):
            try:
                response = client.models.generate_content(
                    model="gemini-3.1-flash-lite",
                    contents=prompt,
                )
                text = response.text.strip()
                time.sleep(REQUEST_DELAY)
                break
            except Exception as e:
                err_str = str(e)
                if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                    import re
                    wait = 20
                    match = re.search(r'retry in ([\d.]+)s', err_str)
                    if match:
                        wait = float(match.group(1)) + 1
                    wait = min(wait * (attempt + 1), 120)
                    print(f"Rate limited on page caption. Waiting {wait:.0f}s ({attempt+1}/4)...")
                    time.sleep(wait)
                    continue
                raise e

        title = "A Moment in Time"
        subtitle = "Some moments are too beautiful to forget."

        for line in text.split('\n'):
            line = line.strip()
            if line.startswith("Title:"):
                title = line.replace("Title:", "").strip().replace("**", "")
            elif line.startswith("Subtitle:"):
                subtitle = line.replace("Subtitle:", "").strip().replace("**", "")

        return {'title': title, 'subtitle': subtitle}

    except Exception as e:
        print(f"Failed to generate page caption: {e}")
        return {
            'title': "A Moment in Time",
            'subtitle': "Some moments are too beautiful to forget."
        }


# ============================================================
# v3: context-aware page captioning
# ============================================================
def infer_album_context(all_photo_captions: list, locations: list) -> str:
    """One cheap Gemini call at the start: infer who/what/where for the whole
    album (e.g. 'A family trip to Paris' / 'Friends road-tripping in Ladakh').
    Returns a short context string used to ground every page caption.
    Falls back to a location-based guess if Gemini is unavailable."""
    api_key = os.environ.get("GEMINI_API_KEY")
    locs = [l for l in (locations or []) if l]
    loc_hint = max(set(locs), key=locs.count) if locs else ""
    if not api_key or not GENAI_AVAILABLE:
        return f"A trip to {loc_hint}." if loc_hint else "A travel album."
    try:
        client = genai.Client(api_key=api_key)
        sample = "\n".join(f"- {c}" for c in all_photo_captions[:25] if c)
        prompt = (
            "Below are descriptions of photos from one album. In ONE short "
            "sentence, state who is in it (family, friends, a couple, solo), "
            "what kind of trip it is, and the main place(s). Be concrete.\n\n"
            f"{sample}\n\n"
            f"{('Main location: ' + loc_hint) if loc_hint else ''}\n"
            "Answer with just the sentence."
        )
        resp = client.models.generate_content(
            model="gemini-3.1-flash-lite", contents=prompt)
        time.sleep(REQUEST_DELAY)
        return (resp.text or "").strip() or (f"A trip to {loc_hint}." if loc_hint else "A travel album.")
    except Exception:
        return f"A trip to {loc_hint}." if loc_hint else "A travel album."


def generate_page_caption_ctx(captions: list, location_name: str = None,
                              album_context: str = "", prior_pages: list = None) -> dict:
    """Context-aware page caption.

    album_context: the one-line album context from infer_album_context().
    prior_pages: list of {'title','subtitle'} for already-captioned pages, so
                 the model keeps continuity and avoids repeating titles.
    Returns {'title','subtitle'} and is a drop-in upgrade of generate_page_caption.
    """
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key or not GENAI_AVAILABLE:
        return {'title': "A Moment in Time",
                'subtitle': "Some moments are too beautiful to forget."}
    try:
        client = genai.Client(api_key=api_key)
        ctx = f"Album context: {album_context}\n" if album_context else ""
        prior = ""
        if prior_pages:
            recent = prior_pages[-4:]
            prior = ("Earlier page titles (do NOT repeat these, keep a flowing "
                     "narrative):\n" + "\n".join(f"- {p.get('title','')}" for p in recent) + "\n")
        photo_lines = "".join(f"- {c}\n" for c in captions if c)
        loc = f"\nLocation: {location_name}\n" if (location_name and location_name.strip()) else ""
        prompt = (
            f"{ctx}{prior}"
            "Here are the photos on THIS page:\n"
            f"{photo_lines}{loc}\n"
            "Write a poetic, evocative title (1 to 3 words MAX) and ONE VERY SHORT "
            "subtitle sentence (under 8 words) for this page. Use the album context so the tone "
            "fits who is in it and where they are. Stay consistent with the "
            "earlier titles' voice but do not reuse them.\n\n"
            "Format EXACTLY:\n"
            "Title: <title>\n"
            "Subtitle: <subtitle>"
        )
        text = ""
        for attempt in range(4):
            try:
                resp = client.models.generate_content(
                    model="gemini-3.1-flash-lite", contents=prompt)
                text = resp.text.strip(); time.sleep(REQUEST_DELAY); break
            except Exception as e:
                if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                    time.sleep(min(20*(attempt+1), 120)); continue
                raise
        title, subtitle = "A Moment in Time", "Some moments are too beautiful to forget."
        for line in text.split("\n"):
            line = line.strip()
            if line.startswith("Title:"):
                title = line.replace("Title:", "").strip().replace("**", "")
            elif line.startswith("Subtitle:"):
                subtitle = line.replace("Subtitle:", "").strip().replace("**", "")
        return {'title': title, 'subtitle': subtitle}
    except Exception as e:
        print(f"Contextual page caption failed: {e}")
        return {'title': "A Moment in Time",
                'subtitle': "Some moments are too beautiful to forget."}
