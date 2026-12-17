"""Lỗi báo cho người gọi: mã cố định để máy đọc, câu tiếng Việt để người đọc."""


class Loi(Exception):
    def __init__(self, ma: str, cau: str, http: int = 400):
        super().__init__(cau)
        self.ma, self.cau, self.http = ma, cau, http

    def dang_json(self) -> dict:
        return {"code": self.ma, "message": self.cau}
