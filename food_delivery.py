import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import math
import threading
import time
import random
from dataclasses import dataclass
from typing import List, Optional, Tuple
from enum import Enum
from PIL import Image, ImageTk, ImageDraw
import os


# ==================== КЛАССЫ ДАННЫХ ====================

class OrderStatus(Enum):
    NO_ORDER = 0
    PREPARING = 1
    ON_THE_WAY = 2
    DELIVERED = 3


@dataclass
class MenuItem:
    id: int
    name: str
    price: int
    emoji: str


@dataclass
class CartItem:
    item: MenuItem
    quantity: int


class Coordinates:
    def __init__(self, lat: float, lng: float):
        self.lat = lat
        self.lng = lng

    def __str__(self):
        return f"({self.lat:.4f}, {self.lng:.4f})"


# ==================== ГЕОГРАФИЯ ЯРОСЛАВЛЯ ====================

class YaroslavlMap:
    """Класс с координатами точек в Ярославле"""

    RESTAURANT = Coordinates(57.6261, 39.8915)

    ADDRESSES = {
        "ул. Свободы, 10": Coordinates(57.6298, 39.8912),
        "ул. Кирова, 15": Coordinates(57.6261, 39.8915),
        "Советская пл., 5": Coordinates(57.6248, 39.8885),
        "Первомайская ул., 25": Coordinates(57.6312, 39.8897),
        "Волжская наб., 12": Coordinates(57.6229, 39.8932),
        "Республиканская ул., 8": Coordinates(57.6285, 39.8788),
        "Тверицкая наб., 3": Coordinates(57.6412, 39.8678),
        "Московский пр-т, 45": Coordinates(57.6089, 39.8802),
        "пр. Ленина, 20": Coordinates(57.6255, 39.8901),
        "ул. Андропова, 15": Coordinates(57.6305, 39.8795),
    }

    @staticmethod
    def geocode(address: str) -> Optional[Tuple[Coordinates, str]]:
        address_lower = address.lower().strip()

        for known_addr, coords in YaroslavlMap.ADDRESSES.items():
            if known_addr.lower() in address_lower or address_lower in known_addr.lower():
                return coords, known_addr

        return None, address

    @staticmethod
    def calculate_distance(coord1: Coordinates, coord2: Coordinates) -> float:
        R = 6371
        lat1, lon1 = math.radians(coord1.lat), math.radians(coord1.lng)
        lat2, lon2 = math.radians(coord2.lat), math.radians(coord2.lng)

        dlat = lat2 - lat1
        dlon = lon2 - lon1

        a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
        c = 2 * math.asin(math.sqrt(a))

        return R * c

    @staticmethod
    def estimate_time(distance_km: float) -> int:
        return max(3, int(distance_km * 3))


# ==================== МЕНЮ ====================

class Menu:
    ITEMS = [
        MenuItem(1, "Маргарита пицца", 490, "🍕"),
        MenuItem(2, "Цезарь с курицей", 420, "🥗"),
        MenuItem(3, "Спагетти карбонара", 380, "🍝"),
        MenuItem(4, "Лимонный тарт", 250, "🍰"),
        MenuItem(5, "Кола 0.5л", 120, "🥤"),
        MenuItem(6, "Бургер с говядиной", 350, "🍔"),
        MenuItem(7, "Картофель фри", 180, "🍟"),
        MenuItem(8, "Греческий салат", 320, "🥗"),
    ]

    @classmethod
    def get_item(cls, item_id: int) -> Optional[MenuItem]:
        for item in cls.ITEMS:
            if item.id == item_id:
                return item
        return None


# ==================== КУРЬЕР ====================

class Courier:
    def __init__(self, start_pos: Coordinates):
        self.position = Coordinates(start_pos.lat, start_pos.lng)
        self.start_pos = Coordinates(start_pos.lat, start_pos.lng)
        self.destination = None
        self.is_moving = False
        self.progress = 0.0
        self.total_distance = 0.0

    def set_destination(self, dest: Coordinates):
        self.destination = dest
        self.start_pos = Coordinates(self.position.lat, self.position.lng)
        self.total_distance = YaroslavlMap.calculate_distance(self.start_pos, dest)
        self.progress = 0.0
        self.is_moving = True

    def update_position(self, delta_progress: float):
        if not self.is_moving or not self.destination:
            return

        self.progress += delta_progress
        if self.progress >= 1.0:
            self.position = Coordinates(self.destination.lat, self.destination.lng)
            self.is_moving = False
            return

        lat = self.start_pos.lat + (self.destination.lat - self.start_pos.lat) * self.progress
        lng = self.start_pos.lng + (self.destination.lng - self.start_pos.lng) * self.progress
        self.position = Coordinates(lat, lng)

    def get_remaining_distance(self) -> float:
        if not self.destination:
            return 0.0
        return YaroslavlMap.calculate_distance(self.position, self.destination)

    def get_remaining_time(self) -> int:
        remaining_dist = self.get_remaining_distance()
        return YaroslavlMap.estimate_time(remaining_dist)

    def get_progress_percent(self) -> float:
        if self.total_distance == 0:
            return 0.0
        remaining = self.get_remaining_distance()
        progress = (self.total_distance - remaining) / self.total_distance * 100
        return min(100, max(0, progress))


# ==================== ГРАФИЧЕСКОЕ ПРИЛОЖЕНИЕ ====================

class DeliveryApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Вкусный Ярославль - Доставка еды")
        self.root.geometry("1200x700")
        self.root.configure(bg="#f5f3ef")

        # Данные приложения
        self.cart: List[CartItem] = []
        self.order_status = OrderStatus.NO_ORDER
        self.user_address: Optional[Coordinates] = None
        self.user_address_name: str = ""
        self.courier = Courier(YaroslavlMap.RESTAURANT)
        self.delivery_thread = None
        self.stop_delivery = False
        self.order_total = 0

        # Устанавливаем адрес по умолчанию
        default_addr = "ул. Свободы, 10"
        self.user_address = YaroslavlMap.ADDRESSES[default_addr]
        self.user_address_name = default_addr

        # Создаем интерфейс
        self.setup_ui()

        # Запускаем обновление статуса
        self.update_status()

    def setup_ui(self):
        """Создание интерфейса"""
        # Основной контейнер
        main_frame = tk.Frame(self.root, bg="#f5f3ef")
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # Левая панель (информация и корзина)
        left_panel = tk.Frame(main_frame, bg="white", width=400, relief=tk.RAISED, bd=1)
        left_panel.pack(side=tk.LEFT, fill=tk.BOTH, expand=False, padx=(0, 10))
        left_panel.pack_propagate(False)

        # Правая панель (карта и статус)
        right_panel = tk.Frame(main_frame, bg="white", relief=tk.RAISED, bd=1)
        right_panel.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        # ========== ЛЕВАЯ ПАНЕЛЬ ==========
        # Заголовок ресторана
        header_frame = tk.Frame(left_panel, bg="white")
        header_frame.pack(fill=tk.X, padx=20, pady=20)

        restaurant_title = tk.Label(header_frame, text="🍕 Bistro Gourmet",
                                    font=("Arial", 20, "bold"), bg="white", fg="#f35b2e")
        restaurant_title.pack(anchor=tk.W)

        restaurant_addr = tk.Label(header_frame, text="📍 г. Ярославль, ул. Кирова, 15",
                                   font=("Arial", 10), bg="white", fg="#7f6b5a")
        restaurant_addr.pack(anchor=tk.W)

        rating = tk.Label(header_frame, text="⭐ 4.8 • 20-35 мин",
                          font=("Arial", 10), bg="white", fg="#7f6b5a")
        rating.pack(anchor=tk.W, pady=(5, 0))

        # Адрес доставки
        address_frame = tk.LabelFrame(left_panel, text="🏠 Адрес доставки",
                                      font=("Arial", 11, "bold"), bg="white", fg="#2c241a")
        address_frame.pack(fill=tk.X, padx=20, pady=10)

        self.address_label = tk.Label(address_frame, text=self.user_address_name,
                                      font=("Arial", 10), bg="white", fg="#2c241a", wraplength=350)
        self.address_label.pack(pady=10, padx=10)

        change_addr_btn = tk.Button(address_frame, text="✏️ Сменить адрес",
                                    command=self.change_address,
                                    bg="#2c241a", fg="white", font=("Arial", 10),
                                    relief=tk.FLAT, cursor="hand2")
        change_addr_btn.pack(pady=(0, 10))

        # Меню
        menu_frame = tk.LabelFrame(left_panel, text="🍽️ Меню",
                                   font=("Arial", 11, "bold"), bg="white", fg="#2c241a")
        menu_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        # Canvas с прокруткой для меню
        menu_canvas = tk.Canvas(menu_frame, bg="white", highlightthickness=0)
        scrollbar = ttk.Scrollbar(menu_frame, orient="vertical", command=menu_canvas.yview)
        scrollable_frame = tk.Frame(menu_canvas, bg="white")

        scrollable_frame.bind("<Configure>", lambda e: menu_canvas.configure(scrollregion=menu_canvas.bbox("all")))
        menu_canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        menu_canvas.configure(yscrollcommand=scrollbar.set)

        menu_canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Добавляем блюда в меню
        for item in Menu.ITEMS:
            item_frame = tk.Frame(scrollable_frame, bg="white", relief=tk.FLAT, bd=1)
            item_frame.pack(fill=tk.X, padx=10, pady=5)

            item_info = tk.Label(item_frame, text=f"{item.emoji} {item.name}\n{item.price} ₽",
                                 font=("Arial", 10), bg="white", justify=tk.LEFT)
            item_info.pack(side=tk.LEFT, padx=10, pady=5)

            add_btn = tk.Button(item_frame, text="➕ Добавить",
                                command=lambda i=item: self.add_to_cart(i),
                                bg="#f35b2e", fg="white", font=("Arial", 9),
                                relief=tk.FLAT, cursor="hand2")
            add_btn.pack(side=tk.RIGHT, padx=10, pady=5)

        # Корзина
        cart_frame = tk.LabelFrame(left_panel, text="🛒 Корзина",
                                   font=("Arial", 11, "bold"), bg="white", fg="#2c241a")
        cart_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        self.cart_text = scrolledtext.ScrolledText(cart_frame, height=8, width=40,
                                                   font=("Arial", 10), bg="#fef7f0")
        self.cart_text.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        self.total_label = tk.Label(cart_frame, text="Итого: 0 ₽",
                                    font=("Arial", 12, "bold"), bg="white", fg="#f35b2e")
        self.total_label.pack(pady=5)

        button_frame = tk.Frame(cart_frame, bg="white")
        button_frame.pack(fill=tk.X, padx=10, pady=10)

        self.checkout_btn = tk.Button(button_frame, text="💳 Оформить заказ",
                                      command=self.checkout,
                                      bg="#f35b2e", fg="white", font=("Arial", 10, "bold"),
                                      relief=tk.FLAT, cursor="hand2")
        self.checkout_btn.pack(side=tk.LEFT, padx=5, expand=True, fill=tk.X)

        clear_cart_btn = tk.Button(button_frame, text="🗑️ Очистить",
                                   command=self.clear_cart,
                                   bg="#a18267", fg="white", font=("Arial", 10),
                                   relief=tk.FLAT, cursor="hand2")
        clear_cart_btn.pack(side=tk.RIGHT, padx=5, expand=True, fill=tk.X)

        # ========== ПРАВАЯ ПАНЕЛЬ ==========
        # Карта (Canvas с рисунком)
        map_frame = tk.Frame(right_panel, bg="#e9e3db")
        map_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        self.map_canvas = tk.Canvas(map_frame, bg="#e9e3db", height=300)
        self.map_canvas.pack(fill=tk.BOTH, expand=True)

        # Статус доставки
        status_frame = tk.LabelFrame(right_panel, text="🚚 Статус доставки",
                                     font=("Arial", 11, "bold"), bg="white")
        status_frame.pack(fill=tk.X, padx=10, pady=10)

        self.status_label = tk.Label(status_frame, text="⏳ Ожидание заказа",
                                     font=("Arial", 12), bg="white", fg="#2c241a")
        self.status_label.pack(pady=10)

        self.progress_bar = ttk.Progressbar(status_frame, length=400, mode='determinate')
        self.progress_bar.pack(pady=5)

        self.time_label = tk.Label(status_frame, text="",
                                   font=("Arial", 10), bg="white", fg="#7f6b5a")
        self.time_label.pack(pady=5)

        self.courier_pos_label = tk.Label(status_frame, text="",
                                          font=("Arial", 9), bg="white", fg="#7f6b5a")
        self.courier_pos_label.pack(pady=5)

        self.update_cart_display()
        self.draw_map()

    def add_to_cart(self, item: MenuItem):
        """Добавление в корзину"""
        if self.order_status != OrderStatus.NO_ORDER:
            messagebox.showwarning("Внимание", "Нельзя добавлять товары во время активного заказа!")
            return

        for cart_item in self.cart:
            if cart_item.item.id == item.id:
                cart_item.quantity += 1
                self.update_cart_display()
                return

        self.cart.append(CartItem(item, 1))
        self.update_cart_display()

    def remove_from_cart(self, index: int):
        """Удаление из корзины"""
        if 0 <= index < len(self.cart):
            del self.cart[index]
            self.update_cart_display()

    def update_cart_display(self):
        """Обновление отображения корзины"""
        self.cart_text.delete(1.0, tk.END)

        if not self.cart:
            self.cart_text.insert(1.0, "Корзина пуста")
        else:
            total = 0
            for i, cart_item in enumerate(self.cart):
                item_total = cart_item.item.price * cart_item.quantity
                total += item_total
                line = f"{cart_item.item.emoji} {cart_item.item.name} x{cart_item.quantity} = {item_total} ₽\n"
                self.cart_text.insert(tk.END, line)

            self.total_label.config(text=f"Итого: {total} ₽")
            self.order_total = total

    def clear_cart(self):
        """Очистка корзины"""
        if self.order_status != OrderStatus.NO_ORDER:
            messagebox.showwarning("Внимание", "Нельзя очистить корзину во время активного заказа!")
            return

        self.cart = []
        self.update_cart_display()

    def change_address(self):
        """Смена адреса"""
        if self.order_status != OrderStatus.NO_ORDER:
            messagebox.showwarning("Внимание", "Нельзя изменить адрес во время активного заказа!")
            return

        # Создаем окно выбора адреса
        addr_window = tk.Toplevel(self.root)
        addr_window.title("Выберите адрес")
        addr_window.geometry("400x300")
        addr_window.configure(bg="white")

        tk.Label(addr_window, text="Выберите адрес доставки:",
                 font=("Arial", 12), bg="white").pack(pady=10)

        listbox = tk.Listbox(addr_window, height=10, font=("Arial", 10))
        listbox.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        for addr in YaroslavlMap.ADDRESSES.keys():
            listbox.insert(tk.END, addr)

        def select_address():
            selection = listbox.curselection()
            if selection:
                addr = listbox.get(selection[0])
                self.user_address = YaroslavlMap.ADDRESSES[addr]
                self.user_address_name = addr
                self.address_label.config(text=addr)
                self.draw_map()
                addr_window.destroy()

        tk.Button(addr_window, text="Выбрать", command=select_address,
                  bg="#f35b2e", fg="white", font=("Arial", 10)).pack(pady=10)

    def checkout(self):
        """Оформление заказа"""
        if not self.cart:
            messagebox.showwarning("Внимание", "Корзина пуста!")
            return

        if not self.user_address:
            messagebox.showwarning("Внимание", "Укажите адрес доставки!")
            return

        if self.order_status != OrderStatus.NO_ORDER:
            messagebox.showwarning("Внимание", "Заказ уже оформлен!")
            return

        # Подтверждение
        result = messagebox.askyesno("Подтверждение",
                                     f"Заказ на сумму {self.order_total} ₽\n"
                                     f"Доставка по адресу: {self.user_address_name}\n\n"
                                     "Подтвердить заказ?")

        if not result:
            return

        # Оформляем заказ
        self.order_status = OrderStatus.PREPARING
        self.status_label.config(text="👨‍🍳 Заказ готовится...")
        self.checkout_btn.config(state=tk.DISABLED)

        # Запускаем доставку в отдельном потоке
        self.stop_delivery = False
        self.delivery_thread = threading.Thread(target=self.simulate_delivery, daemon=True)
        self.delivery_thread.start()

    def simulate_delivery(self):
        """Симуляция доставки"""
        # Приготовление
        time.sleep(3)

        if self.stop_delivery:
            return

        # Переход к доставке
        self.order_status = OrderStatus.ON_THE_WAY
        self.courier.set_destination(self.user_address)

        # Симуляция движения
        while self.order_status == OrderStatus.ON_THE_WAY:
            if self.stop_delivery:
                break

            self.courier.update_position(0.03)

            if not self.courier.is_moving:
                self.order_status = OrderStatus.DELIVERED
                break

            time.sleep(0.5)

        if self.order_status == OrderStatus.DELIVERED:
            time.sleep(1)
            self.root.after(0, self.order_delivered)

    def order_delivered(self):
        """Обработка доставки"""
        self.order_status = OrderStatus.DELIVERED
        self.status_label.config(text="✅ Заказ доставлен! Приятного аппетита!")
        self.progress_bar['value'] = 100
        self.time_label.config(text="Доставлено!")
        self.checkout_btn.config(state=tk.NORMAL)

        messagebox.showinfo("Доставка", "Ваш заказ доставлен! Приятного аппетита!")

        # Очищаем корзину после доставки
        self.cart = []
        self.update_cart_display()

        # Сбрасываем статус через 3 секунды
        self.root.after(3000, self.reset_order)

    def reset_order(self):
        """Сброс заказа"""
        self.order_status = OrderStatus.NO_ORDER
        self.status_label.config(text="⏳ Ожидание заказа")
        self.progress_bar['value'] = 0
        self.time_label.config(text="")
        self.courier = Courier(YaroslavlMap.RESTAURANT)
        self.draw_map()

    def update_status(self):
        """Обновление статуса в интерфейсе"""
        if self.order_status == OrderStatus.ON_THE_WAY:
            progress = self.courier.get_progress_percent()
            remaining_time = self.courier.get_remaining_time()

            self.progress_bar['value'] = progress
            self.time_label.config(text=f"⏱️ Осталось примерно {remaining_time} мин")
            self.courier_pos_label.config(text=f"📍 Курьер: {self.courier.position}")
            self.status_label.config(text=f"🛵 Курьер в пути! {progress:.1f}%")

            # Обновляем карту
            self.draw_map()

        elif self.order_status == OrderStatus.PREPARING:
            self.progress_bar['value'] = 20
            self.time_label.config(text="👨‍🍳 Готовим заказ...")

        self.root.after(1000, self.update_status)

    def draw_map(self):
        """Отрисовка карты"""
        self.map_canvas.delete("all")

        width = self.map_canvas.winfo_width()
        height = self.map_canvas.winfo_height()

        if width <= 1:
            width = 500
            height = 300

        # Координаты для отображения (Ярославль)
        min_lat, max_lat = 57.60, 57.64
        min_lng, max_lng = 39.86, 39.92

        def to_screen(lat, lng):
            x = (lng - min_lng) / (max_lng - min_lng) * width
            y = height - (lat - min_lat) / (max_lat - min_lat) * height
            return x, y

        # Рисуем дороги (сетку)
        for i in range(5):
            y = height * i / 5
            self.map_canvas.create_line(0, y, width, y, fill="#ddd2c4", width=1)
            x = width * i / 5
            self.map_canvas.create_line(x, 0, x, height, fill="#ddd2c4", width=1)

        # Маршрут
        start = to_screen(YaroslavlMap.RESTAURANT.lat, YaroslavlMap.RESTAURANT.lng)
        end = to_screen(self.user_address.lat, self.user_address.lng)
        self.map_canvas.create_line(start[0], start[1], end[0], end[1],
                                    fill="#f35b2e", width=3, dash=(5, 5))

        # Ресторан
        x, y = start
        self.map_canvas.create_oval(x - 10, y - 10, x + 10, y + 10, fill="#2c241a", outline="white", width=2)
        self.map_canvas.create_text(x, y, text="🍕", font=("Arial", 12))
        self.map_canvas.create_text(x, y - 15, text="Ресторан", font=("Arial", 8), fill="#2c241a")

        # Адрес доставки
        x, y = end
        self.map_canvas.create_oval(x - 10, y - 10, x + 10, y + 10, fill="#2c5f2d", outline="white", width=2)
        self.map_canvas.create_text(x, y, text="🏠", font=("Arial", 12))
        self.map_canvas.create_text(x, y - 15, text="Вы", font=("Arial", 8), fill="#2c5f2d")

        # Курьер
        if self.order_status == OrderStatus.ON_THE_WAY:
            courier_pos = to_screen(self.courier.position.lat, self.courier.position.lng)
            x, y = courier_pos
            self.map_canvas.create_oval(x - 8, y - 8, x + 8, y + 8, fill="#f35b2e", outline="white", width=2)
            self.map_canvas.create_text(x, y, text="🛵", font=("Arial", 10))

        # Легенда
        legend_y = 10
        self.map_canvas.create_text(10, legend_y, text="🔵 Ресторан", anchor="nw", font=("Arial", 8), fill="#2c241a")
        self.map_canvas.create_text(10, legend_y + 15, text="🟢 Вы", anchor="nw", font=("Arial", 8), fill="#2c5f2d")
        self.map_canvas.create_text(10, legend_y + 30, text="🟠 Курьер", anchor="nw", font=("Arial", 8), fill="#f35b2e")
        self.map_canvas.create_text(10, legend_y + 45, text="🟠 Маршрут", anchor="nw", font=("Arial", 8), fill="#f35b2e")

    def run(self):
        """Запуск приложения"""
        self.root.mainloop()


# ==================== ЗАПУСК ====================

def main():
    """Точка входа"""
    try:
        app = DeliveryApp()
        app.run()
    except Exception as e:
        print(f"Ошибка: {e}")
        import traceback
        traceback.print_exc()
        input("Нажмите Enter для выхода...")


if __name__ == "__main__":
    main()