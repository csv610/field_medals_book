import os
import re
import json
import time
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
from google import genai
from google.genai import types
from PIL import Image
from io import BytesIO

WORKSPACE_DIR = "/Users/csv610/Projects/MyBooks/Mathematics/FieldMedals"
CHAPTERS_DIR = os.path.join(WORKSPACE_DIR, "chapters")
IMAGES_DIR = os.path.join(WORKSPACE_DIR, "images")

def clean_winner_name(filename):
    # E.g. "1936_jesse_douglas.tex" -> "jesse_douglas"
    base = os.path.splitext(filename)[0]
    parts = base.split("_", 1)
    if len(parts) > 1:
        return parts[1]
    return base

def parse_display_name(file_path):
    # Try to find \chapter{Winner Name}
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            for line in f:
                match = re.search(r"\\chapter\{([^\}]+)\}", line)
                if match:
                    return match.group(1).strip()
    except Exception:
        pass
    # Fallback to formatting filename
    filename = os.path.basename(file_path)
    base = os.path.splitext(filename)[0]
    parts = base.split("_", 1)
    if len(parts) > 1:
        return parts[1].replace("_", " ").title()
    return base.title()

def generate_prompt_for_medalist(client, filename, file_path):
    base = os.path.splitext(filename)[0]
    parts = base.split("_", 1)
    year = parts[0]
    winner_slug = parts[1] if len(parts) > 1 else base
    display_name = parse_display_name(file_path)
    
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read(3000)
    except Exception as e:
        content = ""
        print(f"Error reading file {filename}: {e}")
        
    print(f"Generating image prompt for {display_name} ({year})...")
    
    system_instruction = (
        "You are a professional book illustrator and graphic designer. Your task is to write a highly descriptive prompt for "
        "an AI image generator to create a premium landscape infographic for a math textbook."
    )
    
    prompt = (
        f"Based on the LaTeX chapter excerpt below for Fields Medalist {display_name} ({year}), "
        f"write a single, descriptive prompt for generating a landscape infographic of their major mathematical work.\n\n"
        f"The prompt you generate MUST follow these design rules:\n"
        f"1. Describe a clean, modern, minimalist dashboard or canvas layout on a soft, off-white, light cream, or light gray background (matching the clean aesthetic of NotebookLM/Google AI Studio).\n"
        f"2. Explicitly request to display the text '{display_name}' and 'Fields Medal {year}' in an elegant, crisp sans-serif font.\n"
        f"3. Focus on a single central visual metaphor representing their key mathematical contribution (e.g. geometric lattices, complex manifolds, dynamical system curves, probability trees, or elegant surfaces) drawn with thin, precise vector lines and flat colors.\n"
        f"4. The style must be high-end academic design, with generous whitespace, high-contrast, suitable for printing in a book.\n"
        f"5. NO other text besides the name, year, and 1-2 key labels. Keeping text minimal and clear is critical to avoid spelling errors.\n"
        f"6. Make it look like a vector diagram, flat illustration, or clean architectural drawing, avoiding busy details or textures.\n\n"
        f"LaTeX Chapter Excerpt:\n{content}\n\n"
        f"Output ONLY the final image generation prompt itself. Do not include any explanations, introduction, or quotes."
    )
    
    try:
        res = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.2
            )
        )
        image_prompt = res.text.strip().strip('"').strip("'")
    except Exception as e:
        print(f"API Error generating prompt for {display_name}: {e}")
        image_prompt = (
            f"A clean, minimalist landscape mathematical infographic for Fields Medalist {display_name} ({year}), "
            f"featuring elegant geometric curves and surfaces on a dark theme background. Suitable for a book. "
            f"Features the text '{display_name}' and 'Fields Medal {year}'."
        )
        
    return {
        "key": base,
        "year": year,
        "winner": winner_slug,
        "display_name": display_name,
        "prompt": image_prompt
    }

def main():
    print("Starting infographic generation process...")
    client = genai.Client()
    
    # 1. Gather all chapter files
    if not os.path.exists(CHAPTERS_DIR):
        print(f"Error: chapters directory not found at {CHAPTERS_DIR}")
        return
        
    tex_files = [f for f in os.listdir(CHAPTERS_DIR) if f.endswith(".tex")]
    # Sort files chronologically and alphabetically
    tex_files.sort()
    
    print(f"Found {len(tex_files)} chapter files to process.")
    
    # Create images directory if it doesn't exist
    os.makedirs(IMAGES_DIR, exist_ok=True)
    
    # 2. Generate prompts in parallel
    results = []
    print("Generating prompts for all medalists using gemini-2.5-flash in parallel...")
    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = {}
        for filename in tex_files:
            file_path = os.path.join(CHAPTERS_DIR, filename)
            futures[executor.submit(generate_prompt_for_medalist, client, filename, file_path)] = filename
            
        for future in as_completed(futures):
            filename = futures[future]
            try:
                res_dict = future.result()
                results.append(res_dict)
            except Exception as e:
                print(f"Failed to generate prompt for {filename}: {e}")
                
    # Sort results by key to keep them ordered
    results.sort(key=lambda x: x["key"])
    
    # 3. Create JSONL request file
    jsonl_filename = "batch_requests.jsonl"
    jsonl_path = os.path.join(WORKSPACE_DIR, jsonl_filename)
    print(f"Writing request batch to {jsonl_path}...")
    with open(jsonl_path, "w", encoding="utf-8") as f:
        for item in results:
            req = {
                "key": item["key"],
                "request": {
                    "model": "models/gemini-3.1-flash-image",
                    "contents": [
                        {
                            "parts": [
                                {
                                    "text": item["prompt"]
                                }
                            ]
                        }
                    ],
                    "generationConfig": {
                        "responseModalities": ["IMAGE"],
                        "imageConfig": {
                            "aspectRatio": "16:9"
                        }
                    }
                }
            }
            f.write(json.dumps(req) + "\n")
            
    print(f"Request batch file written: {jsonl_path}")
    
    # 4. Upload JSONL request file
    print("Uploading requests file to Gemini Files API...")
    uploaded_file = client.files.upload(
        file=jsonl_path,
        config=types.UploadFileConfig(
            mime_type='text/plain',
            display_name='fields-medals-infographics-requests'
        )
    )
    print(f"Uploaded! Name: {uploaded_file.name}, State: {uploaded_file.state}")
    
    while uploaded_file.state.name == "PROCESSING":
        print("Waiting for file to be active...")
        time.sleep(2)
        uploaded_file = client.files.get(name=uploaded_file.name)
    print(f"File active! State: {uploaded_file.state}")
    
    # 5. Submit Batch Job
    print("Submitting batch job...")
    batch_job = client.batches.create(
        model="gemini-3.1-flash-image",
        src=uploaded_file.name
    )
    print(f"Batch job created: {batch_job.name}")
    print(f"State: {batch_job.state}")
    
    # 6. Poll for completion
    start_time = time.time()
    while True:
        job = client.batches.get(name=batch_job.name)
        elapsed = time.time() - start_time
        print(f"[{elapsed:.0f}s elapsed] Job state: {job.state.name}")
        
        if job.state.name == "JOB_STATE_SUCCEEDED":
            print("Batch job succeeded!")
            dest_file_name = job.dest.file_name
            print(f"Downloading results from file: {dest_file_name}")
            break
        elif job.state.name in ["JOB_STATE_FAILED", "JOB_STATE_CANCELLED"]:
            print(f"Batch job failed or cancelled. State: {job.state.name}, Error: {job.error}")
            return
            
        time.sleep(15)
        
    # 7. Download and process output file
    try:
        content_bytes = client.files.download(file=dest_file_name)
        lines = content_bytes.decode("utf-8").strip().split("\n")
        print(f"Downloaded results file. Processing {len(lines)} outputs...")
        
        processed_count = 0
        for line_idx, line in enumerate(lines):
            if not line.strip():
                continue
            data = json.loads(line)
            key = data.get("key")
            response = data.get("response", {})
            
            # Extract image bytes
            try:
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
                    print(f"No base64 image data found for key: {key} (line {line_idx+1})")
                    continue
                    
                image_bytes = base64.b64decode(b64_data)
                
                # Convert to PNG using Pillow and save
                image = Image.open(BytesIO(image_bytes))
                output_path = os.path.join(IMAGES_DIR, f"{key}.png")
                image.save(output_path, "PNG")
                print(f"Saved infographic: {output_path}")
                processed_count += 1
            except Exception as e:
                print(f"Failed to process output for key {key}: {e}")
                
        print(f"Completed! Successfully generated and saved {processed_count}/{len(results)} infographics.")
    except Exception as e:
        print(f"Error downloading or processing results: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()
