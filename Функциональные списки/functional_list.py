"""Односвязный список. Узел хранит данные в замыкании и принимает функцию выбора."""

from operator import add, mul


def pair(head, tail):
    return lambda select: select(head, tail)


def head(lst):
    if lst is None:
        raise ValueError("У пустого списка нет головы")
    return lst(lambda first, rest: first)


def tail(lst):
    if lst is None:
        raise ValueError("У пустого списка нет хвоста")
    return lst(lambda first, rest: rest)


def make_list(*args):
    result = None
    for value in reversed(args):
        result = pair(value, result)
    return result


def list_to_string(lst):
    return "[" + ", ".join(map(repr, _values(lst))) + "]"


def list_range(low, high):
    result = None
    for value in range(high, low - 1, -1):
        result = pair(value, result)
    return result


def _values(lst):
    while lst is not None:
        yield head(lst)
        lst = tail(lst)


def foldl(func, lst, acc):
    for value in _values(lst):
        acc = func(acc, value)
    return acc


def list_sum(lst):
    return foldl(add, lst, 0)


def fact(n):
    if n < 0:
        raise ValueError("Факториал определён для неотрицательных целых")
    return foldl(mul, list_range(1, n), 1)


def list_to_py(lst):
    def append(result, value):
        result.append(value)
        return result

    return foldl(append, lst, [])


def list_reverse(lst):
    return foldl(lambda result, value: pair(value, result), lst, None)


def foldr(func, lst, acc):
    for value in _values(list_reverse(lst)):
        acc = func(value, acc)
    return acc


def list_map(func, lst):
    return foldr(lambda value, result: pair(func(value), result), lst, None)


def list_filter(pred, lst):
    def keep(value, result):
        return pair(value, result) if pred(value) else result

    return foldr(keep, lst, None)


def sum_odd_squares(lst):
    odd = list_filter(lambda value: value % 2 != 0, lst)
    return list_sum(list_map(lambda value: value * value, odd))


def list_concat(lst1, lst2):
    return foldr(pair, lst1, lst2)


def list_replace(lst, index, value):
    if not isinstance(index, int):
        raise TypeError("Индекс должен быть целым")
    if index < 0:
        raise IndexError(index)
    prefix = None
    current = lst
    for _ in range(index):
        if current is None:
            raise IndexError(index)
        prefix = pair(head(current), prefix)
        current = tail(current)
    if current is None:
        raise IndexError(index)
    return foldl(lambda rebuilt, item: pair(item, rebuilt), prefix, pair(value, tail(current)))

