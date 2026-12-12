import os
import subprocess
from google import genai

TARGET_REPO_URL = "https://github.com/Abhinav335pathak/netflix"  # <-- PUT THE REAL REPO URL HERE
CLONE_DIR = "external_repo"
STATE_FILE = ".last_commit"

def run_cmd(cmd, cwd=None):
    return subprocess.check_output(cmd, shell=True, cwd=cwd, text=True).strip()

if os.path.exists(CLONE_DIR):
    subprocess.run(f"rm -rf {CLONE_DIR}", shell=True)
run_cmd(f"git clone --depth 5 {TARGET_REPO_URL} {CLONE_DIR}")

latest_commit = run_cmd("git rev-parse HEAD", cwd=CLONE_DIR)
last_processed_commit = ""

if os.path.exists(STATE_FILE):
    with open(STATE_FILE, "r") as f:
        last_processed_commit = f.read().strip()

print(f"Latest commit: {latest_commit} | Last processed: {last_processed_commit}")

if latest_commit == last_processed_commit:
    print("No new changes detected. Exiting.")
    exit(0)

# Scan all files on first run; otherwise check files changed since last run
if not last_processed_commit:
    print("First run detected: scanning all repository files...")
    changed_files = run_cmd("git ls-files", cwd=CLONE_DIR).splitlines()
else:
    try:
        changed_files = run_cmd(f"git diff --name-only {last_processed_commit} HEAD", cwd=CLONE_DIR).splitlines()
    except Exception:
        changed_files = run_cmd("git ls-files", cwd=CLONE_DIR).splitlines()

print(f"Files found to inspect: {changed_files}")

ALLOWED_EXTS = (".md", ".txt", ".py", ".yaml", ".yml", ".json", ".java", ".cpp", ".c", ".js", ".ts", ".sh", ".ipynb", ".html", ".css")
question_context = []

for rel_path in changed_files:
    full_path = os.path.join(CLONE_DIR, rel_path)
    if os.path.isfile(full_path) and rel_path.lower().endswith(ALLOWED_EXTS):
        try:
            with open(full_path, "r", encoding="utf-8") as f:
                question_context.append(f"--- QUESTION FILE: {rel_path} ---\n{f.read()}\n")
        except Exception as e:
            print(f"Could not read {rel_path}: {e}")

if not question_context:
    print("No matching question files found. Updating .last_commit and exiting.")
    with open(STATE_FILE, "w") as f:
        f.write(latest_commit)
    exit(0)

print(f"Sending {len(question_context)} file(s) to Gemini...")
client = genai.Client()
prompt = f"""
You are an expert software and DevOps engineer. Read the newly posted question/task 
from the repository files below and write a clear, complete solution document in Markdown. 
Include step-by-step explanations and working code.

New Repository Files:
{"".join(question_context)[:30000]}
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

print(f"SUCCESS: Saved solution to {solution_filename}")
