import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import database
from app.models import TaskBank

IMG_TAG_RE = re.compile(r"<img[^>]*>")
IMG_SRC_RE = re.compile(r'<img[^>]*\bsrc="([^"]+)"')
SPACES_RE = re.compile(r"[ \t]{2,}")
SPACES_BEFORE_NL_RE = re.compile(r" +\n")
NEWLINES_RE = re.compile(r"\n{3,}")


def clean_text(text: str) -> str:
    cleaned = IMG_TAG_RE.sub(" ", text or "")
    cleaned = SPACES_RE.sub(" ", cleaned)
    cleaned = SPACES_BEFORE_NL_RE.sub("\n", cleaned)
    cleaned = NEWLINES_RE.sub("\n\n", cleaned)
    return cleaned.strip()


def merge_image_urls(image_url: str, srcs) -> str:
    urls = [u.strip() for u in (image_url or "").split("\n") if u.strip()]
    for src in srcs:
        src = src.strip()
        if src and src not in urls:
            urls.append(src)
    return "\n".join(urls)


def main():
    parser = argparse.ArgumentParser(description="Удалить <img> из текста заданий")
    parser.add_argument("--apply", action="store_true", help="записать изменения в БД")
    args = parser.parse_args()

    db = database.new_session()
    try:
        tasks = db.query(TaskBank).filter(TaskBank.text.like("%<img%")).all()
        print(f"Найдено заданий с <img> в тексте: {len(tasks)}")

        changed = 0
        for task in tasks:
            new_text = clean_text(task.text)
            srcs = IMG_SRC_RE.findall(task.text or "")
            new_image_url = merge_image_urls(task.image_url, srcs) or None

            if new_text == (task.text or "") and new_image_url == (task.image_url or None):
                continue

            changed += 1
            if args.apply:
                task.text = new_text
                task.image_url = new_image_url

        if args.apply:
            db.commit()
            print(f"Обновлено заданий: {changed}")
        else:
            print(f"Будет обновлено заданий: {changed} (для записи запусти с --apply)")
    finally:
        db.close()


if __name__ == "__main__":
    main()
