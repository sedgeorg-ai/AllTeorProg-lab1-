"""Вычислительные модели для лабораторной по блокчейну."""

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256 as _sha256
from hmac import compare_digest
from itertools import count
from random import Random
from statistics import mean


def transactions_per_hour(networks):
    hourly = {}
    for name, tps in networks.items():
        hourly[name] = tps * 60 * 60
    return hourly, max(hourly, key=hourly.__getitem__, default=None)


def read_limits(writes):
    minimum, maximum = 100, 10_000
    return minimum * writes, maximum * writes


def sha256(text):
    return _sha256(text.encode()).hexdigest()


@dataclass(frozen=True)
class Block:
    index: int
    data: str
    prev_hash: str

    def calc_hash(self):
        return sha256(f"{self.index}{self.data}{self.prev_hash}")

    @property
    def hash(self):
        return self.calc_hash()


def sample_chain():
    start = Block(0, "Начало журнала", "0")
    stored = Block(1, "Датчик: 18.2", start.hash)
    confirmed = Block(2, "Проверка показания", stored.hash)
    return start, stored, confirmed


def mine(data, difficulty):
    if not 0 <= difficulty <= 64:
        raise ValueError("Сложность должна находиться в диапазоне 0–64")
    prefix = "0" * difficulty
    for nonce in count():
        digest = sha256(f"{data}{nonce}")
        if digest.startswith(prefix):
            return nonce, digest


def merkle_root(transactions):
    layer = [sha256(tx) for tx in transactions]
    if not layer:
        return None
    while len(layer) > 1:
        layer = [
            sha256(layer[index] + layer[min(index + 1, len(layer) - 1)])
            for index in range(0, len(layer), 2)
        ]
    return layer[0]


def attack_threat(share):
    return share > 1 / 2


def create_tangle(count):
    generator = Random(42)
    graph = {}
    for index in range(count):
        graph[index] = generator.sample(range(index), 2) if index >= 2 else []
    return graph


def confirmation_time(n, k=1000):
    if n <= 0:
        raise ValueError("В модели требуется хотя бы одна транзакция")
    return k / n


def index_address(transactions, address):
    matching = []
    balance = 0
    for tx in transactions:
        incoming = tx["to"] == address
        outgoing = tx["from"] == address
        if incoming or outgoing:
            matching.append(tx)
            balance += tx["amount"] * (int(incoming) - int(outgoing))
    return matching, balance


def subgraph_stats(log):
    totals = Counter()
    for name, quantity in log:
        totals[name] += quantity
    leader = totals.most_common(1)
    return dict(totals), leader[0][0] if leader else None, sum(totals.values())


def sign(message, private_key):
    return sha256(f"{message}{private_key}")


def verify(message, private_key, signature):
    return compare_digest(sign(message, private_key), signature)


def quantum_states(n):
    if n < 0:
        raise ValueError("Число кубитов должно быть неотрицательным")
    return 1 << n


def factorize(n):
    if n < 1:
        raise ValueError("Введите положительное целое число")
    factors = []
    candidate = 2
    while candidate * candidate <= n:
        if n % candidate == 0:
            factors.append(candidate)
            n //= candidate
        else:
            candidate += 1 if candidate == 2 else 2
    if n != 1:
        factors.append(n)
    return factors


def growth_forecast(generations):
    if len(generations) < 2 or any(value <= 0 for value in generations):
        raise ValueError("Нужны минимум два положительных значения")
    ratios = [current / generations[index - 1]
              for index, current in enumerate(generations) if index]
    average = mean(ratios)
    return ratios, average, round(generations[-1] * average)


def main():
    networks = {"Ethereum": 30, "Binance Smart Chain": 160, "Solana": 50_000}
    transactions = [
        {"from": "A12", "to": "B07", "amount": 28},
        {"from": "B07", "to": "A12", "amount": 13},
        {"from": "A12", "to": "A12", "amount": 2},
        {"from": "C03", "to": "B07", "amount": 7},
    ]
    subgraphs = [("swaps", 26), ("tokens", 41), ("swaps", 38)]
    message, key = "Показание: 18.2", "учебный ключ"
    signature = sign(message, key)
    results = (
        transactions_per_hour(networks),
        read_limits(500),
        [(block.index, block.hash[:12], block.prev_hash[:12]) for block in sample_chain()],
        sha256("blockchain"),
        mine("block1", 4),
        merkle_root(["Т-101", "Т-207", "Т-308", "Т-402"]),
        [(share, attack_threat(share)) for share in (0.3, 0.51, 0.49, 0.6)],
        create_tangle(6),
        [(n, confirmation_time(n)) for n in (10, 100, 1000)],
        index_address(transactions, "A12"),
        subgraph_stats(subgraphs),
        (verify(message, key, signature), verify("Показание: 19.2", key, signature)),
        [(n, quantum_states(n)) for n in (1, 2, 8, 127)],
        [(n, factorize(n)) for n in (15, 21, 91)],
        growth_forecast([127, 433, 1121]),
    )
    for task, result in enumerate(results, 1):
        print(f"{task:02}. {result}")


if __name__ == "__main__":
    main()

