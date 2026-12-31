import json

from app.services.ai.model_manager import ai_model_manager


def main() -> int:
    prepared = ai_model_manager.prepare_checkpoints()
    print(json.dumps(prepared, indent=2, ensure_ascii=False))
    print("Both AI checkpoints are present in the persistent model directory.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
