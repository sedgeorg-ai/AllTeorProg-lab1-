"""Базовые операции, циклы и самостоятельные аналоги встроенных функций."""

from decimal import Decimal, ROUND_HALF_UP
from math import isqrt
from operator import iadd, ifloordiv, imod, imul, ipow, isub, itruediv


def convert_types(data):
    result = []
    for item in data:
        if isinstance(item, str):
            try:
                item = int(item)
            except ValueError:
                try:
                    item = float(item)
                except ValueError:
                    pass
        else:
            item = str(item)
        result.append(item)
    return result


def swap_values(a, b):
    a, b = b, a
    return a, b


def bool_transform(value):
    return not not value


def compound_operations(a, b):
    operations = (iadd, isub, imul, itruediv, ifloordiv, imod, ipow)
    return [operation(a, b) for operation in operations]


def check_type(value, expected_type):
    known_types = {kind.__name__: kind for kind in (int, float, str, list, bool)}
    return type(value) is known_types.get(expected_type)


def logical_and(a, b, c):
    return all((a, b, c))


def logical_or(a, b, c):
    return any((a, b, c))


def is_between(value, low, high):
    if low <= value <= high:
        return True
    return False


def print_even_numbers(n):
    for even in range(2, n + 1, 2):
        print(even)


def countdown_while(n):
    current = n
    while current > 0:
        print(current)
        current -= 1


def skip_multiples(n, multiple):
    for candidate in range(1, n + 1):
        if candidate % multiple == 0:
            continue
        print(candidate)


def if_elif_else_chain(x):
    if x == 0:
        return "zero"
    elif x < 0:
        return "negative"
    else:
        return "positive"


def abs_value(x):
    return -x if x < 0 else x


def binary_representation(n):
    magnitude = -n if n < 0 else n
    digits = ["1" if magnitude & (1 << bit) else "0"
              for bit in range(magnitude.bit_length() - 1, -1, -1)]
    prefix = "-" if n < 0 else ""
    return prefix + ("".join(digits) or "0")


def custom_round(number, ndigits):
    quantum = Decimal(1).scaleb(-ndigits)
    return float(Decimal(str(number)).quantize(quantum, rounding=ROUND_HALF_UP))


def find_max_min(numbers):
    values = iter(numbers)
    try:
        largest = smallest = next(values)
    except StopIteration:
        return None, None
    for value in values:
        if value > largest:
            largest = value
        if value < smallest:
            smallest = value
    return largest, smallest


def all_true(iterable):
    for value in iterable:
        if not value:
            return False
    return True


def any_true(iterable):
    for value in iterable:
        if value:
            return True
    return False


def custom_enumerate(sequence, start=0):
    pairs = []
    for element in sequence:
        pairs.append((start, element))
        start += 1
    return pairs


def custom_filter(func, iterable):
    return [value for value in iterable if func(value)]


def custom_map(func, iterable):
    return [func(value) for value in iterable]


def custom_zip(list1, list2):
    second = iter(list2)
    pairs = []
    for first_value in list1:
        try:
            second_value = next(second)
        except StopIteration:
            break
        pairs.append((first_value, second_value))
    return pairs


def custom_reversed(sequence):
    return [sequence[index] for index in range(len(sequence) - 1, -1, -1)]


def custom_sorted(iterable, reverse=False):
    ordered = list(iterable)
    for index in range(1, len(ordered)):
        current = ordered[index]
        position = index
        while position > 0:
            earlier = ordered[position - 1]
            move = earlier < current if reverse else current < earlier
            if not move:
                break
            ordered[position] = earlier
            position -= 1
        ordered[position] = current
    return ordered


def sum_digits(n):
    remainder = abs_value(n)
    total = 0
    while remainder:
        remainder, digit = divmod(remainder, 10)
        total += digit
    return total


def count_vowels(text):
    vowels = set("aeiouаеёиоуыэюя")
    return sum(character.casefold() in vowels for character in text)


def power(base, exp):
    remaining = abs_value(exp)
    result = 1
    while remaining:
        remaining, odd = divmod(remaining, 2)
        if odd:
            result *= base
        if remaining:
            base *= base
    return 1 / result if exp < 0 else result


def is_prime(n):
    if n < 2:
        return False
    for divisor in range(2, isqrt(n) + 1):
        if n % divisor == 0:
            return False
    return True


def factorial(n):
    if n < 0:
        raise ValueError("Факториал определён для неотрицательных целых")
    product = 1
    while n > 1:
        product *= n
        n -= 1
    return product


def fibonacci(n):
    if n < 0:
        raise ValueError("Индекс должен быть неотрицательным")
    previous, current = 1, 0
    for _ in range(n):
        following = previous + current
        previous = current
        current = following
    return current

