import os
import subprocess
from google import genai

TARGET_REPO_URL = "https://github.com/Abhinav335pathak/netflix"  # <-- REPLACE THIS URL
CLONE_DIR = "external_repo"
STATE_FILE = ".last_commit"

def run_cmd(cmd, cwd=None):
    return subprocess.check_output(cmd, shell=True, cwd=cwd, text=True).strip()

if os.path.exists(CLONE_DIR):
    subprocess.run(f"rm -rf {CLONE_DIR}", shell=True)
run_cmd(f"git clone --depth 2 {TARGET_REPO_URL} {CLONE_DIR}")

latest_commit = run_cmd("git rev-parse HEAD", cwd=CLONE_DIR)
last_processed_commit = ""

if os.path.exists(STATE_FILE):
    with open(STATE_FILE, "r") as f:
        last_processed_commit = f.read().strip()

if latest_commit == last_processed_commit:
    print("No new changes detected. Exiting.")
    exit(0)

try:
    changed_files = run_cmd("git diff --name-only HEAD~1 HEAD", cwd=CLONE_DIR).splitlines()
except Exception:
    changed_files = run_cmd("git ls-files", cwd=CLONE_DIR).splitlines()

question_context = []
for rel_path in changed_files:
    full_path = os.path.join(CLONE_DIR, rel_path)
    if os.path.isfile(full_path) and rel_path.endswith((".md", ".txt", ".py", ".yaml", ".yml", ".json", ".java", ".cpp")):
        try:
            with open(full_path, "r", encoding="utf-8") as f:
                question_context.append(f"--- QUESTION FILE: {rel_path} ---\n{f.read()}\n")
        except Exception:
            pass

if not question_context:
    with open(STATE_FILE, "w") as f:
        f.write(latest_commit)
    exit(0)

client = genai.Client()
prompt = f"""
You are an expert software and DevOps engineer. Read the newly posted question/task 
from the repository files below and write a clear, complete solution document in Markdown. 
Include step-by-step explanations and working code.

New Repository Files:
{"".join(question_context)}
"""

response = client.models.generate_content(
    model="gemini-2.5-flash",
    contents=prompt,
)

short_hash = latest_commit[:7]
solution_filename = f"solutions/solution_{short_hash}.md"
os.makedirs("solutions", exist_ok=True)

with open(solution_filename, "w", encoding="utf-8") as f:
    f.write(response.text)

with open(STATE_FILE, "w") as f:
    f.write(latest_commit)

print(f"Saved solution to {solution_filename}")
