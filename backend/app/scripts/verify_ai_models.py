import json
import sys

from app.services.ai.model_manager import ai_model_manager


def main() -> int:
    result = ai_model_manager.load_all()
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))

    if not result.get("success"):
        print(
            "\nVERIFICATION FAILED: one or more models could not be loaded "
            "and smoke-tested. Read each model's error field above.",
            file=sys.stderr,
        )
        return 1

    print(
        "\nVERIFICATION PASSED: both models loaded, passed a forward-pass "
        "smoke test, and their output/task metadata was validated."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
