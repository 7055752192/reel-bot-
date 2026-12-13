name: Generate daily reels
on:
  schedule:
    - cron: "30 0 * * *"      # 6:00 AM IST daily
  workflow_dispatch:
permissions:
  contents: write
concurrency: { group: reels, cancel-in-progress: false }
jobs:
  generate:
    runs-on: ubuntu-latest
    timeout-minutes: 150
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.11" }
      - run: sudo apt-get update && sudo apt-get install -y fonts-dejavu-core ffmpeg
      - run: pip install -r requirements.txt
      - run: python generate.py
        env:
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
          PEXELS_API_KEY: ${{ secrets.PEXELS_API_KEY }}
          PIXABAY_API_KEY: ${{ secrets.PIXABAY_API_KEY }}
          GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
          YOUTUBE_API_KEY: ${{ secrets.YOUTUBE_API_KEY }}
          TELEGRAM_BOT_TOKEN: ${{ secrets.TELEGRAM_BOT_TOKEN }}
          TELEGRAM_CHAT_ID: ${{ secrets.TELEGRAM_CHAT_ID }}
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
          NICHE: "dark stories: creepy facts, unsolved mysteries, haunted places, true crime in India and the world"
      - run: |
          git config user.name bot && git config user.email bot@users.noreply.github.com
          git add pending.json && git commit -m "pending reels" || true
          git pull --rebase -X theirs origin main || true
          git push || true
