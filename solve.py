import os, sys
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
from transformers import AutoTokenizer, AutoModelForSeq2SeqLM

tokenizer = AutoTokenizer.from_pretrained("./devops_model", local_files_only=True)
model = AutoModelForSeq2SeqLM.from_pretrained("./devops_model", local_files_only=True)

def ask_model(task):
    prompt = task if task.startswith("Task:") else f"Task: {task}"
    inputs = tokenizer(prompt, return_tensors="pt")
    outputs = model.generate(**inputs, max_new_tokens=512, num_beams=2)
    raw = tokenizer.decode(outputs[0], skip_special_tokens=True)
    return raw.replace("||NL||", "\n").replace("||IN||", "  ")

if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(ask_model(" ".join(sys.argv[1:])))
    else: 
        print("Offline DevOps Assistant Ready (type 'exit' to quit)")
        while True:
            q = input("\nTask: ").strip()
            if q.lower() in ("exit", "quit"): break
            if q: print("\n" + ask_model(q))
