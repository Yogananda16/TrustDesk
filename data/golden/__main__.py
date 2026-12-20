"""Rebuild the golden set: python -m data.golden"""

from data.golden.build import QUESTIONS_FILE, build_questions, write_questions


def main() -> None:
    questions = build_questions()
    write_questions(questions)
    print(f"Wrote {len(questions)} questions to {QUESTIONS_FILE}")


if __name__ == "__main__":
    main()
