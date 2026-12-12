import os
import subprocess
from google import genai
from google.genai import types

TARGET_REPO_URL = "https://github.com/Abhinav335pathak/netflix"  # <-- KEEP YOUR TARGET REPO URL HERE
CLONE_DIR = "external_repo"
STATE_FILE = ".last_commit"

# Primary model from your error message + fallbacks if Google updates model names
GEMINI_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-2.5-pro",
]

def run_cmd(cmd, cwd=None):
    return subprocess.check_output(cmd, shell=True, cwd=cwd, text=True).strip()

# 1. Clone external repo with enough depth to compare commits
if os.path.exists(CLONE_DIR):
    subprocess.run(f"rm -rf {CLONE_DIR}", shell=True)
run_cmd(f"git clone --depth 10 {TARGET_REPO_URL} {CLONE_DIR}")

latest_commit = run_cmd("git rev-parse HEAD", cwd=CLONE_DIR)
last_processed_commit = ""

if os.path.exists(STATE_FILE):
    with open(STATE_FILE, "r") as f:
        last_processed_commit = f.read().strip()

print(f"Latest commit: {latest_commit} | Last processed: {last_processed_commit}")

# 2. Exit if this commit was already processed
if latest_commit == last_processed_commit:
    print("No new commit detected. Exiting.")
    exit(0)

# 3. Get ONLY files added/modified in the new commit (ignore old existing files)
if last_processed_commit:
    try:
        # --diff-filter=AM grabs only Added (A) or Modified (M) files since last run
        changed_files = run_cmd(
            f"git diff --name-only --diff-filter=AM {last_processed_commit} HEAD",
            cwd=CLONE_DIR,
        ).splitlines()
    except Exception:
        changed_files = run_cmd(
            "git diff --name-only --diff-filter=AM HEAD~1 HEAD",
            cwd=CLONE_DIR,
        ).splitlines()
else:
    # Even on the very first run, inspect ONLY the single latest commit (HEAD)
    print("First run: checking ONLY files from the latest commit (ignoring older files)...")
    try:
        changed_files = run_cmd(
            "git diff --name-only --diff-filter=AM HEAD~1 HEAD",
            cwd=CLONE_DIR,
        ).splitlines()
    except Exception:
        # Only triggers if the repo has literally 1 commit in its entire history
        changed_files = run_cmd("git ls-files", cwd=CLONE_DIR).splitlines()

print(f"New/modified files in latest commit: {changed_files}")

ALLOWED_TEXT_EXTS = (
    ".md", ".txt", ".py", ".yaml", ".yml", ".json",
    ".java", ".cpp", ".c", ".js", ".ts", ".sh", ".ipynb", ".html", ".css"
)

contents_payload = [
    "You are an expert professor and software engineer. Analyze ONLY the newly committed files below and provide a clear, complete solution document in Markdown with step-by-step explanations and working code."
]
files_added = 0

for rel_path in changed_files:
    full_path = os.path.join(CLONE_DIR, rel_path)
    if not os.path.isfile(full_path):
        continue

    if rel_path.lower().endswith(".pdf"):
        try:
            with open(full_path, "rb") as f:
                pdf_bytes = f.read()
            contents_payload.append(
                types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf")
            )
            files_added += 1
            print(f"Added new PDF: {rel_path}")
        except Exception as e:
            print(f"Could not read PDF {rel_path}: {e}")

    elif rel_path.lower().endswith(ALLOWED_TEXT_EXTS) or "." not in os.path.basename(rel_path):
        try:
            with open(full_path, "r", encoding="utf-8") as f:
                contents_payload.append(f"--- NEW FILE: {rel_path} ---\n{f.read()[:25000]}\n")
            files_added += 1
            print(f"Added new text/code file: {rel_path}")
        except Exception as e:
            print(f"Could not read text file {rel_path}: {e}")

if files_added == 0:
    print("No new question files in this commit. Updating .last_commit and exiting.")
    with open(STATE_FILE, "w") as f:
        f.write(latest_commit)
    exit(0)

# 4. Call Gemini using the required model (with automatic fallback)
client = genai.Client()
response = None

for model_name in GEMINI_MODELS:
    try:
        print(f"Sending {files_added} file(s) to {model_name}...")
        response = client.models.generate_content(
            model=model_name,
            contents=contents_payload,
        )
        print(f"Success using model: {model_name}")
        break
    except Exception as e:
        print(f"Model {model_name} failed: {e}")

if response is None:
    raise RuntimeError("All configured Gemini models failed to generate a response.")

# 5. Save solution for this commit and record the commit hash
short_hash = latest_commit[:7]
solution_filename = f"solutions/solution_{short_hash}.md"
os.makedirs("solutions", exist_ok=True)

with open(solution_filename, "w", encoding="utf-8") as f:
    f.write(response.text)

with open(STATE_FILE, "w") as f:
    f.write(latest_commit)

print(f"SUCCESS: Saved solution to {solution_filename}")
