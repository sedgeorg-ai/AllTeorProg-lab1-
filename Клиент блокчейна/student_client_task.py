"""Учебный клиент. Формат заголовка и поля JSON совпадают с заданием."""

import argparse
from hashlib import sha256
from itertools import count
from time import time

import requests


class Block:
    """Блок с данными студента и вычисляемым Proof-of-Work."""

    NUM_ZEROS = 4

    def __init__(self, index, surname, group, prev_hash,
                 message="Привет, блокчейн!", timestamp=None, nonce=0):
        self.index = index
        self.surname = surname
        self.group = group
        self.prev_hash = prev_hash
        self.message = message
        self.timestamp = time() if timestamp is None else timestamp
        self.nonce = nonce
        self.hash = None

    @property
    def data(self):
        return f"{self.surname}, группа {self.group} — {self.message}"

    def header(self):
        fields = (self.index, self.prev_hash, self.data, self.timestamp, self.nonce)
        return "|".join(str(field) for field in fields)

    def calc_hash(self):
        return sha256(self.header().encode("utf-8")).hexdigest()

    def mine(self):
        prefix = "0" * self.NUM_ZEROS
        for candidate in count(self.nonce):
            self.nonce = candidate
            digest = self.calc_hash()
            if digest[:self.NUM_ZEROS] == prefix:
                self.hash = digest
                return candidate, digest

    def to_dict(self):
        fields = ("index", "timestamp", "data", "surname", "group", "prev_hash", "nonce", "hash")
        return {field: getattr(self, field) for field in fields}


class StudentClient:
    """Получение вершины цепочки, подготовка блока и отправка преподавателю."""

    def __init__(self, server_url, surname, group):
        address = server_url.strip().rstrip("/")
        self.server = address if address.startswith(("http://", "https://")) else "http://" + address
        self.surname = surname
        self.group = group

    def get_last_block(self):
        response = requests.get(self.server + "/last_block", timeout=10)
        return response.json()

    def create_block(self, last, message):
        return Block(last["index"] + 1, self.surname, self.group,
                     prev_hash=last["hash"], message=message)

    def submit(self, block):
        response = requests.post(self.server + "/add_block", json=block.to_dict(), timeout=10)
        return response.status_code, response.json()

    def show_chain(self):
        response = requests.get(self.server + "/chain", timeout=10)
        print("Текущая цепочка преподавателя")
        for item in response.json()["chain"]:
            identity = "ГЕНЕЗИС" if item["index"] == 0 else f"{item['surname']} ({item['group']})"
            print(f"  #{item['index']} {identity}  {item['prev_hash'][:12]} → {item['hash'][:12]}")

    def run(self, message="Привет, блокчейн!"):
        print(f"Сервер {self.server}, участник {self.surname} ({self.group})")
        result = None
        for attempt in range(1, 6):
            block = self.create_block(self.get_last_block(), message)
            nonce, digest = block.mine()
            print(f"Попытка {attempt}, блок #{block.index}, nonce={nonce}, hash={digest[:20]}…")
            status, result = self.submit(block)
            if result.get("accepted"):
                print(f"БЛОК ПРИНЯТ. Номер #{result['index']}, длина цепочки {result['chain_length']}.")
                break
            print(f"Блок отклонён. {result.get('reason', 'Причина отсутствует в ответе')}")
            if status != 409 or "last_block" not in result:
                break
            print("Цепочка изменилась — перемайниваем после запроса актуальной вершины.")
        self.show_chain()
        return result

    @classmethod
    def main(cls):
        parser = argparse.ArgumentParser(description=cls.__doc__)
        parser.add_argument("--server", required=True, help="Адрес учебного сервера")
        parser.add_argument("--surname", required=True)
        parser.add_argument("--group", required=True)
        parser.add_argument("--message", default="Блок лабораторной группы")
        args = parser.parse_args()
        client = cls(server_url=args.server, surname=args.surname, group=args.group)
        try:
            response = client.run(args.message)
        except (requests.RequestException, ValueError, KeyError) as error:
            parser.exit(1, f"Ошибка обмена с сервером: {error}\n")
        return 0 if response and response.get("accepted") else 1


if __name__ == "__main__":
    raise SystemExit(StudentClient.main())

