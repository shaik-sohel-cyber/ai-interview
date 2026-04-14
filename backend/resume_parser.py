import os
import re
import json
import fitz # PyMuPDF
import urllib.request
import urllib.error

GITHUB_API_USER_AGENT = "JobGenesisResumeAgent/1.0"


def _clean_text(text: str) -> str:
    return " ".join(text.split())


def _extract_github_repos(text: str) -> list[tuple[str, str]]:
    pattern = r"https?://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)(?:/|\b)"
    repos = []
    for owner, repo in re.findall(pattern, text):
        repos.append((owner, repo))
    return list(dict.fromkeys(repos))


def _github_api_get(url: str, token: str | None = None) -> str | None:
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": GITHUB_API_USER_AGENT,
    })
    if token:
        req.add_header("Authorization", f"token {token}")

    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        print(f"GitHub API HTTPError {e.code} for {url}")
    except Exception as e:
        print(f"GitHub API error for {url}: {e}")
    return None


def _fetch_github_project_context(owner: str, repo: str) -> str | None:
    token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
    repo_url = f"https://api.github.com/repos/{owner}/{repo}"
    repo_json = _github_api_get(repo_url, token)
    if not repo_json:
        return None

    try:
        repo_data = json.loads(repo_json)
    except json.JSONDecodeError:
        return None

    description = repo_data.get("description") or "No description available."
    language = repo_data.get("language") or "Unknown"
    stars = repo_data.get("stargazers_count", 0)
    topics = repo_data.get("topics", [])
    topics_text = ", ".join(topics) if topics else "none"

    readme_url = f"https://api.github.com/repos/{owner}/{repo}/readme"
    req = urllib.request.Request(readme_url, headers={
        "Accept": "application/vnd.github.v3.raw",
        "User-Agent": GITHUB_API_USER_AGENT,
    })
    if token:
        req.add_header("Authorization", f"token {token}")

    readme_text = None
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            readme_text = resp.read().decode("utf-8")
    except Exception:
        # fallback to raw.githubusercontent if API readme fails
        for branch in ["main", "master"]:
            fallback_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/README.md"
            try:
                with urllib.request.urlopen(fallback_url, timeout=10) as resp:
                    readme_text = resp.read().decode("utf-8")
                    break
            except Exception:
                continue

    readme_excerpt = "No README available." if not readme_text else " ".join(readme_text.strip().split())[:1000]
    return (
        f"GitHub repository {owner}/{repo}: {description} "
        f"(primary language: {language}, stars: {stars}, topics: {topics_text}). "
        f"README excerpt: {readme_excerpt}"
    )


def parse_resume_to_context(pdf_bytes: bytes) -> str:
    """
    Parses PDF bytes and extracts text.
    If a GitHub repository URL is found, it enriches the resume context
    with repo metadata and README excerpts.
    """
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        text = ""
        for page in doc:
            text += page.get_text()

        text = _clean_text(text)
        github_repos = _extract_github_repos(text)
        github_context = []

        for owner, repo in github_repos:
            project_context = _fetch_github_project_context(owner, repo)
            if project_context:
                github_context.append(project_context)

        if github_context:
            text += "\n\nGitHub Projects:\n" + "\n".join(github_context)

        return text[:12000]
    except Exception as e:
        print(f"Error parsing PDF: {e}")
        return "Resume data unavailable due to parsing error."
