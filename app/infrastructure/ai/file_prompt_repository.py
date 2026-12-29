from pathlib import Path


class FilePromptRepository:
    def __init__(self, prompt_path: Path, non_admin_policy_path: Path) -> None:
        self.prompt_path = prompt_path
        self.non_admin_policy_path = non_admin_policy_path

    def load_system_prompt(self) -> str:
        prompt = self.prompt_path.read_text(encoding="utf-8").strip()
        if not prompt:
            raise ValueError(f"Prompt kosong: {self.prompt_path}")
        return prompt

    def load_non_admin_policy(self) -> str:
        policy = self.non_admin_policy_path.read_text(encoding="utf-8").strip()
        if not policy:
            raise ValueError(f"Guardrail non-admin kosong: {self.non_admin_policy_path}")
        return policy
