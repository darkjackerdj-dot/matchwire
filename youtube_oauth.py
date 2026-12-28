import shutil
import subprocess
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/youtube.readonly",
]

BASE_DIR = Path(__file__).resolve().parent
SECRET_FILE = BASE_DIR / "youtube_client_secret.json"
TOKEN_FILE = BASE_DIR / "youtube_token.json"


def main() -> None:
    flow = InstalledAppFlow.from_client_secrets_file(
        str(SECRET_FILE),
        SCOPES,
    )

    credentials = flow.run_local_server(
        port=0,
        access_type="offline",
        prompt="consent",
    )

    token_json = credentials.to_json()
    TOKEN_FILE.write_text(token_json)
    print(f"✅ Fresh YouTube OAuth token created: {TOKEN_FILE.name}")

    gh_bin = shutil.which("gh")
    if gh_bin:
        try:
            subprocess.run(
                [gh_bin, "secret", "set", "YOUTUBE_TOKEN_JSON"],
                input=token_json.encode("utf-8"),
                cwd=str(BASE_DIR),
                check=True,
            )
            print("✅ Updated GitHub Actions secret: YOUTUBE_TOKEN_JSON")

            subprocess.run(
                [gh_bin, "workflow", "run", "matchwire-youtube.yml"],
                cwd=str(BASE_DIR),
                check=True,
            )
            print("🚀 Triggered GitHub Actions workflow to resume queued uploads!")
        except subprocess.CalledProcessError as exc:
            print(f"⚠️ Could not sync GitHub secret/workflow automatically: {exc}")


if __name__ == "__main__":
    main()
