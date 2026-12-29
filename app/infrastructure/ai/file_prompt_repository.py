from pathlib import Path


class FilePromptRepository:
    def __init__(self, prompt_path: Path) -> None:
        self.prompt_path = prompt_path

    def load_system_prompt(self) -> str:
        prompt = self.prompt_path.read_text(encoding="utf-8").strip()
        if not prompt:
            raise ValueError(f"Prompt kosong: {self.prompt_path}")
        return prompt
