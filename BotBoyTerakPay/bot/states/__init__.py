"""
FSM holatlari (106-bo'lim).

FSM FAQAT matn kiritish kerak bo'lgan joyda ishlatiladi (summa, izoh,
murojaat matni, qidiruv). Oddiy navigatsiya callback orqali — FSM'siz.

Bitta umumiy holat yetarli: qaysi kiritish kutilayotgani FSM ma'lumotidagi
`input.kind` da saqlanadi, ishlovchi esa ekranlar registridan olinadi.
"""

from aiogram.fsm.state import State, StatesGroup


class Input(StatesGroup):
    text = State()
