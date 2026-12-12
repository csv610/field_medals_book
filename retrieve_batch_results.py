import os
import json
import base64
from google import genai
from PIL import Image
from io import BytesIO

WORKSPACE_DIR = "/Users/csv610/Projects/MyBooks/Mathematics/FieldMedals"
IMAGES_DIR = os.path.join(WORKSPACE_DIR, "images")
BATCH_JOB_NAME = "batches/gufn5fd1bx0nunfr9kl16kin15fxz76uo7tj"

def main():
    print(f"Retrieving results for batch job {BATCH_JOB_NAME}...")
    client = genai.Client()
    
    # 1. Get job status
    job = client.batches.get(name=BATCH_JOB_NAME)
    print(f"Job state: {job.state.name}")
    
    if job.state.name != "JOB_STATE_SUCCEEDED":
        print(f"Job is not completed yet (state: {job.state.name}). Cannot retrieve results.")
        return
        
    dest_file_name = job.dest.file_name
    print(f"Results file resource name: {dest_file_name}")
    
    # Create images directory if it doesn't exist
    os.makedirs(IMAGES_DIR, exist_ok=True)
    
    # 2. Download results file
    print("Downloading results file...")
    content_bytes = client.files.download(file=dest_file_name)
    lines = content_bytes.decode("utf-8").strip().split("\n")
    print(f"Downloaded results file containing {len(lines)} lines.")
    
    # 3. Process each line
    processed_count = 0
    for line_idx, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            data = json.loads(line)
            key = data.get("key")
            response = data.get("response", {})
            
            candidates = response.get("candidates", [])
            if not candidates:
                print(f"No candidates found for key: {key} (line {line_idx+1})")
                continue
            parts = candidates[0].get("content", {}).get("parts", [])
            if not parts:
                print(f"No parts found for key: {key} (line {line_idx+1})")
                continue
            
            inline_data = parts[0].get("inlineData", {})
            b64_data = inline_data.get("data")
            if not b64_data:
                print(f"No base64 data found for key: {key} (line {line_idx+1})")
                continue
                
            image_bytes = base64.b64decode(b64_data)
            
            # Save as PNG
            image = Image.open(BytesIO(image_bytes))
            output_path = os.path.join(IMAGES_DIR, f"{key}.png")
            image.save(output_path, "PNG")
            print(f"[{processed_count+1}/68] Saved infographic: {output_path}")
            processed_count += 1
            
        except Exception as e:
            print(f"Error processing line {line_idx+1}: {e}")
            
    print(f"\nDone! Successfully processed and saved {processed_count} infographics to {IMAGES_DIR}.")

if __name__ == "__main__":
    main()
