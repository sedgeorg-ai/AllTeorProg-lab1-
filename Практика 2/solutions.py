from collections import Counter, defaultdict
from functools import cache
from itertools import groupby
from pathlib import Path
import random
import re
import string
import sys

DATA = Path(__file__).with_name("data")

# 2.2
def keyword_only(*, name, count=1):
    return name * count


# 3.1–3.9
def numbers(s): return [float(item) for item in s]
def distinct(s): return len(dict.fromkeys(s))
def reverse(s): return s[::-1]
def indices(s, x): return [position for position in range(len(s)) if s[position] == x]
def sum_even_indices(s): return sum(value for position, value in enumerate(s) if position % 2 == 0)
def longest(s): return max(s, key=len, default=None)
def is_harshad(n): return n > 0 and n % sum(map(int, str(n))) == 0
def random_string(limit, rng=random): return "".join(rng.choice(string.ascii_letters) for _ in range(rng.randrange(limit + 1)))
def rle_encode(s): return [(value, sum(1 for _ in run)) for value, run in groupby(s)]


# 4.1 – диапазоны групп по данным data/groups.csv.
def generate_groups():
    groups = {
        "ИВБО": [(24, 10, 12), (24, 20, 22)],
        "ИКБО": [(24, 10, 15), (24, 20, 24), (23, 30, 32),
                 (24, 40, 43), (24, 50, 51), (24, 60, 68), (24, 70, 71)],
        "ИМБО": [(24, 1, 2)],
        "ИНБО": [(24, 10, 12), (24, 20, 22), (24, 30, 31)],
        "УНБО": [(24, 4, 5), (24, 7, 7)],
    }
    return [f"{prefix}-{i:02d}-{year}" for prefix, ranges in groups.items()
            for year, first, last in ranges for i in range(first, last + 1)]


def my_print(*values, sep=" ", end="\n", file=None, flush=False):
    sep = " " if sep is None else sep
    end = "\n" if end is None else end
    if not isinstance(sep, str) or not isinstance(end, str):
        raise TypeError("sep и end должны быть строками или None")
    stream = sys.stdout if file is None else file
    stream.write(sep.join(str(value) for value in values) + end)
    if flush:
        stream.flush()


def tea_decrypt(v, k):
    v0, v1 = v
    k0, k1, k2, k3 = k
    total, delta, mask = 0xC6EF3720, 0x9E3779B9, 0xFFFFFFFF
    for _ in range(32):
        v1 = (v1 - (((v0 << 4) + k2) ^ (v0 + total) ^ ((v0 >> 5) + k3))) & mask
        v0 = (v0 - (((v1 << 4) + k0) ^ (v1 + total) ^ ((v1 >> 5) + k1))) & mask
        total = (total - delta) & mask
    return v0, v1


# 5.1–5.2
def ham_dist_naive(a, b):
    if a < 0 or b < 0:
        raise ValueError("Ожидаются неотрицательные числа")
    different = 0
    while a or b:
        different += (a & 1) != (b & 1)
        a >>= 1
        b >>= 1
    return different


def ham_dist(a, b): return bin(a ^ b).count("1")


def encode_val(width, repeat, value):
    if width < 0 or repeat < 1 or not 0 <= value < (1 << width):
        raise ValueError("Недопустимая ширина, кратность или значение")
    bits = f"{value:0{width}b}" if width else ""
    repeated = "".join(bit * repeat for bit in bits)
    return int(repeated, 2) if repeated else 0


def decode_val(width, repeat, value):
    if width < 0 or repeat < 1 or not 0 <= value < (1 << (width * repeat)):
        raise ValueError("Недопустимая ширина, кратность или значение")
    bits = f"{value:0{width * repeat}b}" if width else ""
    answer = []
    for offset in range(0, len(bits), repeat):
        block = bits[offset:offset + repeat]
        ones = block.count("1")
        if ones * 2 == repeat:
            raise ValueError("В группе нет большинства")
        answer.append("1" if ones * 2 > repeat else "0")
    return int("".join(answer), 2) if answer else 0


# 5.3–5.5. Общая рекуррентная функция для расстояния и трассировки.
def _prefix_distances(a, b):
    @cache
    def distance(i, j):
        if i == 0 or j == 0:
            return max(i, j)
        if a[i - 1] == b[j - 1]:
            return distance(i - 1, j - 1)
        return 1 + min(distance(i - 1, j - 1), distance(i - 1, j), distance(i, j - 1))
    return distance


def lev_dist(a, b):
    return _prefix_distances(a, b)(len(a), len(b))


def _edit_script(a, b):
    distance = _prefix_distances(a, b)
    i, j = len(a), len(b)
    while i or j:
        if i and j and a[i - 1] == b[j - 1]:
            i, j = i - 1, j - 1
        elif i and j and distance(i, j) == 1 + distance(i - 1, j - 1):
            yield "замена", i - 1, j - 1
            i, j = i - 1, j - 1
        elif i and distance(i, j) == 1 + distance(i - 1, j):
            yield "удаление", i - 1, None
            i -= 1
        else:
            yield "вставка", i, j - 1
            j -= 1


def lev_dist_ops(a, b):
    return [name for name, _, _ in reversed(list(_edit_script(a, b)))]


def lev_dist_gen(a, b):
    commands = []
    for name, i, j in _edit_script(a, b):
        if name == "замена":
            commands.append(f"x[{i}] = y[{j}]")
        elif name == "удаление":
            commands.append(f"del x[{i}]")
        else:
            commands.append(f"x.insert({i}, y[{j}])")
    return commands


# 5.6–5.7. Две соседние переставленные буквы стоят одну операцию.
LOOKALIKES = str.maketrans("aABcCeEHKkMmoOpPTxXyY", "аАВсСеЕНКкМмоОрРТхХуУ")


def edit_distance(a, b, transpose=False):
    previous = list(range(len(b) + 1))
    older = None
    for i, first in enumerate(a, 1):
        current = [i]
        for j, second in enumerate(b, 1):
            value = min(previous[j] + 1, current[-1] + 1,
                        previous[j - 1] + (first != second))
            if transpose and i >= 2 and j >= 2 and first == b[j - 2] and a[i - 2] == second:
                value = min(value, older[j - 2] + 1)
            current.append(value)
        older, previous = previous, current
    return previous[-1]


@cache
def word_data(path=DATA / "words.txt"):
    freqs, by_length = {}, defaultdict(list)
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if line.strip():
            word, count = line.rsplit(maxsplit=1)
            word = word.lower()
            freqs[word] = int(count)
    for word in freqs:
        by_length[len(word)].append(word)
    return freqs, by_length


@cache
def correct_word(word, improved=False):
    freqs, by_length = word_data()
    normalized = (word.translate(LOOKALIKES) if improved else word).lower()
    if normalized in freqs:
        return normalized
    original = _noise_keys(normalized, 2)
    best = None
    for length in range(max(1, len(normalized) - 2), len(normalized) + 3):
        for candidate in by_length[length]:
            if not original.intersection(_noise_keys(candidate, 2)):
                continue
            distance = edit_distance(normalized, candidate, improved)
            if distance <= 2:
                score = (distance, -freqs[candidate], candidate)
                if best is None or score < best:
                    best = score
    return best[2] if best else word.lower()


def _noise_keys(word, depth):
    keys = level = {word}
    for _ in range(depth):
        level = {value[:i] + value[i + 1:] for value in level for i in range(len(value))}
        keys |= level
    return keys


def spell(text, improved=False):
    def replace(match):
        word = match[0]
        if not re.search("[А-Яа-яЁё]", word):
            return word
        fixed = correct_word(word, improved)
        return fixed.upper() if word.isupper() else fixed.capitalize() if word.istitle() else fixed
    return re.sub(r"[^\W\d_]+(?:-[^\W\d_]+)*", replace, text)
