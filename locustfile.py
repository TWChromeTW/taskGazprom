from locust import HttpUser, task, between
import random


class TelemetryUser(HttpUser):
    wait_time = between(1, 2)

    def on_start(self):
        # Создаём пользователя
        username = f"user_{random.randint(1, 10000)}"
        resp = self.client.post("/users/", json={"username": username})
        if resp.status_code == 200:
            self.user_id = resp.json().get("user_id")
        else:
            self.user_id = None

        # Создаём устройство и привязываем к пользователю
        self.device_id = f"dev_{random.randint(1, 100000)}"
        if self.user_id:
            self.client.post(
                f"/users/{self.user_id}/devices/",
                json={"device_id": self.device_id}
            )

        # Отправляем первые данные
        self._send_data()

    def _send_data(self):
        self.client.post(f"/devices/{self.device_id}/data", json={
            "x": random.uniform(-100.0, 100.0),
            "y": random.uniform(-100.0, 100.0),
            "z": random.uniform(-100.0, 100.0)
        })

    @task(3)
    def send_data(self):
        self._send_data()

    @task(1)
    def request_analysis(self):
        axis = random.choice(["x", "y", "z"])
        response = self.client.post(
            f"/analyze/device/{self.device_id}?axis={axis}"
        )
        if response.status_code == 200:
            task_id = response.json().get("task_id")
            self.client.get(f"/tasks/{task_id}")

    @task(1)
    def request_analysis_with_period(self):
        """Анализ за период (последние ~60 секунд для теста)"""
        axis = random.choice(["x", "y", "z"])
        from_dt = "2020-01-01T00:00:00"
        self.client.post(
            f"/analyze/device/{self.device_id}?axis={axis}&from_dt={from_dt}"
        )