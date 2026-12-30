from app.application.ports import UserDataRepository


class DeleteUserData:
    def __init__(self, user_data: UserDataRepository) -> None:
        self.user_data = user_data

    async def execute(self, user_id: int) -> dict[str, int]:
        if user_id <= 0:
            raise ValueError("User ID tidak valid.")
        return await self.user_data.delete_user_data(user_id)
