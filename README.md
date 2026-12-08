# The Lost & Found Detective

An AI-powered **4-Agent Campus Lost & Found Platform** built with **FastAPI**, **Tailwind CSS**, and **Google Gemini** (with automatic local Demo/Mock fallback when no API key is configured).

## 4-Agent Architecture (`agents.py`)
1. **Intake & Vision Agent (`vision_agent`)**: Extracts structured attributes (`category`, `item_name`, `primary_color`, `brand`, `visible_marks`, `hidden_detail`, `summary`) from uploaded photos and descriptions.
2. **Matcher Agent (`matcher_agent`)**: Compares new Lost or Found submissions against active items in the opposite pool using semantic, visual, and campus location proximity scoring (`0–100%`) without exposing sealed `hidden_detail` fields.
3. **Verification Detective Agent (`detective_agent`)**: Generates 2 blind ownership verification questions from the Found item's sealed `hidden_detail` and evaluates claimant answers to approve legitimate owners or block impostors.
4. **Recovery Coordinator Agent (`coordinator_agent`)**: Automatically triggers on verified ownership to mark the item `RECOVERED`, issue an `LFD-XXXX` Pickup Handoff Code, and generate pickup instructions.

## Quick Start
```bash
pip install -r requirements.txt
# Optional: copy .env.example to .env and add GEMINI_API_KEY
uvicorn main:app --host 127.0.0.1 --port 8000
```
Open **http://127.0.0.1:8000** in your browser. On first boot, `data.json` and 6 seeded campus items (including a deliberate near-miss black backpack pair) are created automatically.
