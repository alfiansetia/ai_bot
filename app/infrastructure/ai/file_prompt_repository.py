from pathlib import Path


class FilePromptRepository:
    def __init__(
        self,
        prompt_path: Path,
        non_admin_policy_path: Path,
        reminder_prompt_path: Path | None = None,
    ) -> None:
        self.prompt_path = prompt_path
        self.non_admin_policy_path = non_admin_policy_path
        self.reminder_prompt_path = reminder_prompt_path or prompt_path.with_name(
            "reminder.md"
        )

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

    def load_reminder_prompt(self) -> str:
        prompt = self.reminder_prompt_path.read_text(encoding="utf-8").strip()
        if not prompt:
            raise ValueError(f"Prompt pengingat kosong: {self.reminder_prompt_path}")
        return prompt
