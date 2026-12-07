"""Loopback-only candidate LoRA server. No hosted API and no secret input required."""
import hashlib
import os
import threading
from pathlib import Path

import torch
from fastapi import FastAPI
from peft import PeftModel
from pydantic import BaseModel
from transformers import AutoModelForImageTextToText, AutoProcessor
import uvicorn

base_path = os.environ["FINOPD_BASE_MODEL"]
adapter_path = os.environ["FINOPD_ADAPTER"]
model_id = os.environ.get("FINOPD_SERVED_MODEL", "finopd-r16-candidate")
processor = AutoProcessor.from_pretrained(base_path, local_files_only=True)
base = AutoModelForImageTextToText.from_pretrained(base_path, dtype=torch.bfloat16,
                                                device_map="cuda:0", local_files_only=True)
model = PeftModel.from_pretrained(base, adapter_path, local_files_only=True).eval()
adapter_hash = hashlib.sha256((Path(adapter_path)/"adapter_model.safetensors").read_bytes()).hexdigest()
lock = threading.Lock()
app = FastAPI()

class Chat(BaseModel):
    model: str
    messages: list[dict]
    max_tokens: int = 256
    temperature: float = 0

@app.get("/v1/models")
def models():
    return {"data": [{"id": model_id, "adapter_sha256": adapter_hash,
                       "status": "candidate; not verified for paper Table 1"}]}

@app.post("/v1/chat/completions")
def chat(req: Chat):
    from fastapi import HTTPException
    if req.model != model_id: raise HTTPException(404, "Model not served")
    if sum(len(str(m.get("content", ""))) for m in req.messages) > 16000:
        raise HTTPException(413, "Prompt too large")
    with lock, torch.inference_mode():
        # Multimodal processors require typed content even for text-only prompts.
        messages = [{**m, "content": [{"type": "text", "text": m["content"]}]
                     if isinstance(m.get("content"), str) else m.get("content", [])}
                    for m in req.messages]
        inputs = processor.apply_chat_template(messages, add_generation_prompt=True,
                    tokenize=True, return_dict=True, return_tensors="pt", enable_thinking=False).to(model.device)
        output = model.generate(**inputs, max_new_tokens=max(1,min(req.max_tokens,512)), do_sample=False)
        tokens = output[0,inputs.input_ids.shape[1]:]
        content = processor.tokenizer.decode(tokens, skip_special_tokens=True)
    return {"model": model_id, "choices": [{"message": {"role": "assistant", "content": content}}],
            "usage": {"prompt_tokens": inputs.input_ids.shape[1], "completion_tokens": len(tokens)},
            "adapter_sha256": adapter_hash}

if __name__ == "__main__": uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("FINOPD_MODEL_PORT","8766")))
