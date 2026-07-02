import torch
from PIL import Image
from transformers import CLIPProcessor, CLIPModel
import pillow_heif

try:
    pillow_heif.register_heif_opener()
except Exception:
    pass

class ImageEmbedder:
    def __init__(self, model_name="openai/clip-vit-base-patch32"):
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        print(f"Loading CLIP model on {self.device}...")
        self.model = CLIPModel.from_pretrained(model_name).to(self.device)
        self.processor = CLIPProcessor.from_pretrained(model_name)
    
    def get_embedding(self, image_path: str):
        try:
            image = Image.open(image_path).convert("RGB")
            inputs = self.processor(images=image, return_tensors="pt").to(self.device)
            
            with torch.no_grad():
                vision_outputs = self.model.vision_model(pixel_values=inputs['pixel_values'])
                # Use the pooled output (CLS token) from the vision encoder
                image_features = vision_outputs.pooler_output
                # Project through the visual projection layer
                image_features = self.model.visual_projection(image_features)
                        
            # Normalize features
            image_features = image_features / image_features.norm(p=2, dim=-1, keepdim=True)
            return image_features.cpu().numpy().flatten()
        except Exception as e:
            print(f"Failed to extract embedding for {image_path}: {e}")
            return None
