# -*- coding: utf-8 -*-
"""Аналитический отчёт «ТехноМаркет» по выгрузке за 2023–2024 годы.

Запуск: python technomarket.py
Пути определяются относительно этого файла, а не рабочей папки терминала.
Результаты: otchet.xlsx, charts/*.png, conclusions.md.
"""
from pathlib import Path
import os
import tempfile

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "technomarket_coursework_figures"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np
import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.utils import get_column_letter


BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
CHARTS = BASE / "charts"
MONEY = '#,##0.00'


def show(title, value):
    print(f"\n{title}")
    if isinstance(value, (pd.DataFrame, pd.Series)):
        print(value.to_string())
    else:
        print(value)


# ======================================================================
# Блок 1. Загрузка и первичный осмотр
# ======================================================================
def load_data():
    orders = pd.read_csv(DATA / "orders.csv", sep=";", decimal=",", encoding="utf-8-sig")
    customers = pd.read_csv(DATA / "customers.csv", encoding="utf-8-sig")
    returns = pd.read_csv(DATA / "returns.csv", encoding="utf-8-sig")
    products = pd.read_excel(DATA / "products.xlsx", sheet_name="Товары")
    suppliers = pd.read_excel(DATA / "products.xlsx", sheet_name="Поставщики")
    for name, frame in {
        "Заказы": orders, "Клиенты": customers, "Возвраты": returns,
        "Товары": products, "Поставщики": suppliers,
    }.items():
        show(f"1.2. {name}: размер {frame.shape}", frame.head())
        show(f"Типы полей — {name}", frame.dtypes)
    print("\n1.3. Общая информация о заказах")
    orders.info()
    show("Описательная статистика заказов", orders.describe())
    # 1.4. Исходные размеры: orders 4230x9, customers 610x7,
    # returns 320x4; в products.xlsx лист «Товары» 124x7,
    # лист «Поставщики» 5x4. Размеры выше также вычисляются при запуске.
    # «Дата», «Дата_рождения», «Дата_регистрации» прочитаны как строки,
    # поскольку CSV не хранит тип datetime, а форматы дат заказов смешаны.
    # customer_id в orders стал float из-за пропусков; далее используем Int64.
    # Скидка_процент также float из-за пропусков. Цена корректно числовая.
    return orders, customers, returns, products, suppliers


# ======================================================================
# Блок 2. Очистка данных
# ======================================================================
def clean_data(orders, customers, products):
    orders, customers, products = orders.copy(), customers.copy(), products.copy()
    audit = []

    def record(operation, count):
        audit.append({"Операция": operation, "Количество": int(count)})

    record("Исходных строк заказов", len(orders))
    # Сначала удаляем именно полные дубли исходных строк.
    record("Удалено полных дублей заказов", orders.duplicated().sum())
    orders = orders.drop_duplicates().copy()
    record("Удалено полных дублей клиентов", customers.duplicated().sum())
    customers = customers.drop_duplicates().copy()
    # ISO YYYY-MM-DD разбираем отдельно: dayfirst=True может поменять
    # местами месяц и день у ISO-строк с обоими значениями <= 12.
    # Для DD.MM.YYYY и DD/MM/YYYY сохраняем требуемый dayfirst=True.
    raw_dates = orders["Дата"].astype("string")
    is_iso = raw_dates.str.fullmatch(r"\d{4}-\d{2}-\d{2}")
    dates = pd.Series(pd.NaT, index=orders.index, dtype="datetime64[ns]")
    dates.loc[is_iso] = pd.to_datetime(raw_dates.loc[is_iso], format="%Y-%m-%d", errors="coerce")
    dates.loc[~is_iso] = pd.to_datetime(
        raw_dates.loc[~is_iso], format="mixed", dayfirst=True, errors="coerce"
    )
    orders["Дата"] = dates
    record("Нераспознанных дат заказов", orders["Дата"].isna().sum())
    record("Дат ISO, разобранных год-месяц-день", is_iso.sum())
    if orders["Дата"].isna().any():
        raise ValueError("Есть нераспознанные даты: исправьте источник перед расчётами")
    record("Удалено заказов с количеством <= 0", orders["Количество"].le(0).sum())
    orders = orders.loc[orders["Количество"].gt(0)].copy()
    record("Скидок заполнено нулём", orders["Скидка_процент"].isna().sum())
    orders["Скидка_процент"] = orders["Скидка_процент"].fillna(0)
    orders["customer_id"] = orders["customer_id"].astype("Int64")
    record("Заказов без клиента, сохранено", orders["customer_id"].isna().sum())
    customers["customer_id"] = customers["customer_id"].astype("Int64")
    record("Пропусков пола заполнено", customers["Пол"].isna().sum())
    customers["Пол"] = customers["Пол"].fillna("Не указан")
    customers["Город"] = customers["Город"].str.strip().str.title()
    customers["Дата_рождения"] = pd.to_datetime(customers["Дата_рождения"], errors="coerce")
    customers["Дата_регистрации"] = pd.to_datetime(customers["Дата_регистрации"], errors="raise")
    # Возраст и пол не выдумываем: пропуски даты рождения сохраняются.
    products["Бренд"] = products["Бренд"].str.strip()
    record("Себестоимостей заполнено медианой категории", products["Себестоимость"].isna().sum())
    medians = products.groupby("Категория")["Себестоимость"].transform("median")
    products["Себестоимость"] = products["Себестоимость"].fillna(medians)
    if products["Себестоимость"].isna().any():
        raise ValueError("В категории нет данных для медианной себестоимости")
    if orders["order_id"].duplicated().any():
        raise ValueError("Нарушено условие: один order_id должен соответствовать одной строке")
    if not orders["Скидка_процент"].between(0, 100).all() or orders["Цена"].lt(0).any():
        raise ValueError("Недопустимая цена или скидка")
    record("Заказов после очистки", len(orders))
    record("Клиентов после очистки", len(customers))
    audit = pd.DataFrame(audit)
    show("Блок 2. Результаты очистки", audit)
    return orders, customers, products, audit


# ======================================================================
# Блок 3. Новые признаки, фильтрация и сортировка
# ======================================================================
def add_features(orders, products):
    catalog = products.set_index("product_id")
    if not catalog.index.is_unique:
        raise ValueError("В каталоге повторяются идентификаторы товаров")
    if not orders["product_id"].isin(catalog.index).all():
        raise ValueError("В заказах есть товары, отсутствующие в каталоге")
    sales = orders.join(catalog.drop(columns="Цена"), on="product_id", validate="many_to_one")
    net_unit_price = sales["Цена"].mul(1 - sales["Скидка_процент"].div(100))
    quantity = sales["Количество"]
    sales = sales.assign(
        Выручка=net_unit_price.mul(quantity),
        Себестоимость_позиции=sales["Себестоимость"].mul(quantity),
        Год=sales["Дата"].dt.year,
        Месяц=sales["Дата"].dt.month,
    )
    sales["Прибыль"] = sales["Выручка"].sub(sales["Себестоимость_позиции"])
    preview_columns = ["order_id", "Дата", "Наименование", "Количество", "Скидка_процент", "Выручка"]
    top_online = sales.loc[sales["Канал"].eq("Онлайн") & sales["Скидка_процент"].gt(0), preview_columns]
    show("3.4. Онлайн-заказы со скидкой, 10 крупнейших", top_online.nlargest(10, "Выручка"))
    return sales


def aggregate_sales(sales):
    metrics = sales.assign(Средняя_скидка=sales["Скидка_процент"].div(100))
    by_category = metrics.groupby("Категория").agg(
        Выручка=("Выручка", "sum"),
        Прибыль=("Прибыль", "sum"),
        Заказы=("order_id", "nunique"),
        Средняя_скидка=("Средняя_скидка", "mean"),
    )
    by_channel = sales.pivot_table(
        index="Канал", values=["Выручка", "order_id"],
        aggfunc={"Выручка": "sum", "order_id": "nunique"},
    ).rename(columns={"order_id": "Заказы"})[["Выручка", "Заказы"]]
    by_category = by_category.sort_values("Выручка", ascending=False)
    by_channel = by_channel.sort_values("Выручка", ascending=False)
    average_check = sales["Выручка"].sum() / sales["order_id"].nunique()
    show("4.1, 4.4. Выручка, прибыль, количество заказов и скидка", by_category)
    show("4.2. Итоги по каналам", by_channel)
    show("4.3. Средний чек, руб.", round(average_check, 2))
    return by_category, by_channel, average_check


def join_customers(sales, customers):
    wide = sales.merge(customers, on="customer_id", how="left", validate="many_to_one")
    if len(wide) != len(sales) or not np.isclose(wide["Выручка"].sum(), sales["Выручка"].sum()):
        raise AssertionError("Объединение изменило число заказов или выручку")
    # Не теряем выручку неизвестных клиентов в группировках.
    wide["Город"] = wide["Город"].fillna("Не указан")
    wide["Сегмент"] = wide["Сегмент"].fillna("Не указан")
    by_city = wide.groupby("Город")["Выручка"].sum().sort_values(ascending=False).to_frame()
    by_segment = wide.groupby("Сегмент").agg(
        Выручка=("Выручка", "sum"), Заказы=("order_id", "nunique")
    )
    by_segment["Средний_чек"] = by_segment["Выручка"] / by_segment["Заказы"]
    by_segment = by_segment.sort_values("Выручка", ascending=False)
    show("5.1. Широкая таблица, первые 5 строк", wide.head())
    show("5.2. Топ-5 городов", by_city.drop(index="Не указан", errors="ignore").head(5))
    show("5.3. Сегменты клиентов", by_segment)
    return wide, by_city, by_segment


# ======================================================================
# Блок 6. Сводная таблица и возвраты
# ======================================================================
def analyze_returns(wide, returns):
    pivot = pd.pivot_table(wide, index="Категория", columns="Канал", values="Выручка",
                           aggfunc="sum", fill_value=0)
    joined = returns.merge(wide, on="order_id", how="left", validate="many_to_one", indicator=True)
    unmatched = int(joined["_merge"].eq("left_only").sum())
    linked = joined.loc[joined["_merge"].eq("both")].copy()
    # Повторные возвраты считаем по единицам, а долю — по уникальным заказам.
    returned_qty = linked.groupby("order_id")["Количество_возврата"].sum()
    ordered_qty = wide.set_index("order_id")["Количество"]
    if (returned_qty > ordered_qty.reindex(returned_qty.index)).any():
        raise ValueError("Возвращено больше единиц, чем было заказано")
    linked["Возвращённая_выручка"] = (
        linked["Количество_возврата"] * linked["Цена"] * (1 - linked["Скидка_процент"] / 100)
    )
    by_return_category = linked.groupby("Категория").agg(
        Возвращено_единиц=("Количество_возврата", "sum"),
        Возвращённая_выручка=("Возвращённая_выручка", "sum"),
    ).sort_values("Возвращено_единиц", ascending=False)
    by_reason = joined.groupby("Причина")["Количество_возврата"].sum().sort_values(ascending=False).to_frame()
    top_returns = linked.groupby(["product_id", "Наименование"])["Количество_возврата"].sum().nlargest(5).to_frame()
    rate = linked["order_id"].nunique() / wide["order_id"].nunique()
    show("6.1. Категория × Канал", pivot)
    show("6.2. Возвращённые единицы по категориям", by_return_category)
    show("6.2. Возвращённые единицы по причинам", by_reason)
    show("6.3. Доля заказов с возвратом", f"{rate:.2%}")
    show("Возвратов без действительного заказа", unmatched)
    show("6.4. Топ-5 товаров по количеству возвращённых единиц", top_returns)
    return pivot, linked, by_return_category, by_reason, top_returns, rate, unmatched


# ======================================================================
# Блок 7. Временные ряды и сезонность
# ======================================================================
def analyze_months(wide):
    periods = wide["Дата"].dt.to_period("M")
    months = pd.period_range(periods.min(), periods.max(), freq="M")
    monthly = wide.groupby(periods)["Выручка"].sum().reindex(months, fill_value=0).to_frame()
    monthly.index = monthly.index.to_timestamp(how="end").normalize()
    monthly["Среднее_3_месяца"] = monthly["Выручка"].rolling(window=3).mean()
    best = monthly["Выручка"].idxmax()
    worst = monthly["Выручка"].idxmin()
    results = []
    for year, rows in monthly.groupby(monthly.index.year):
        regular = rows.loc[rows.index.quarter < 4, "Выручка"].mean()
        final_quarter = rows.loc[rows.index.quarter == 4, "Выручка"].mean()
        if pd.notna(final_quarter) and pd.notna(regular) and regular != 0:
            results.append(f"{year}: среднее за месяц IV квартала изменилось на {final_quarter / regular - 1:+.1%} к январю–сентябрю.")
    show("7. Помесячная выручка", monthly)
    show("7.2. Месяцы с максимумом и минимумом", f"{best:%Y-%m} / {worst:%Y-%m}")
    return monthly, best, worst, " ".join(results)


def create_charts(by_category, by_channel, monthly, top_products):
    CHARTS.mkdir(exist_ok=True)
    main_color = "#40665D"
    accent = "#B76A49"

    def save(figure, filename):
        figure.savefig(CHARTS / filename, dpi=170, facecolor="white")
        plt.close(figure)

    def axes(size, axis):
        figure, ax = plt.subplots(figsize=size, layout="constrained")
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_axisbelow(True)
        ax.grid(axis=axis, color="#dfe6e2", linewidth=0.7)
        return figure, ax

    figure, ax = axes((10, 5), "y")
    bars = ax.bar(by_category.index, by_category["Выручка"].div(1e6), color=main_color)
    bars[0].set_color(accent)
    ax.bar_label(bars, fmt="%.1f", padding=3)
    ax.set(title="Выручка по товарным категориям", xlabel="Категория", ylabel="Млн ₽")
    ax.tick_params(axis="x", labelrotation=20)
    ax.margins(y=0.16)
    save(figure, "01_categories.png")

    figure, ax = axes((11, 5), "y")
    dates = monthly.index.to_period("M").to_timestamp()
    ax.fill_between(dates, monthly["Выручка"].div(1e6), color=main_color, alpha=0.12)
    ax.plot(dates, monthly["Выручка"].div(1e6), color=main_color, marker=".", label="По месяцам")
    ax.plot(dates, monthly["Среднее_3_месяца"].div(1e6), color=accent, linestyle="--", label="Среднее за 3 месяца")
    ax.set_xticks(dates[::3])
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%m.%Y"))
    ax.set(title="Динамика продаж за 2023–2024 годы", xlabel="Месяц", ylabel="Млн ₽")
    ax.legend(frameon=False)
    save(figure, "02_monthly.png")

    figure, ax = plt.subplots(figsize=(7, 5), layout="constrained")
    amounts = by_channel["Выручка"]
    _, _, shares = ax.pie(
        amounts, labels=amounts.index, colors=[main_color, accent],
        startangle=120, counterclock=False, autopct="%.1f%%",
        wedgeprops={"width": 0.52, "edgecolor": "white"}, pctdistance=0.75,
    )
    for share in shares:
        share.set_color("white")
        share.set_fontweight("bold")
    ax.set_title("Как распределяется выручка по каналам")
    save(figure, "03_channels.png")

    figure, ax = axes((11, 6), "x")
    best = top_products.head(10).iloc[::-1]
    labels = best["Наименование"].astype(str) + " · " + best["product_id"].astype(str)
    bars = ax.barh(labels, best["Выручка"].div(1e6), color=main_color)
    ax.bar_label(bars, fmt="%.2f", padding=4)
    ax.margins(x=0.15)
    ax.set(title="Десять товаров с максимальной выручкой", xlabel="Млн ₽", ylabel="Товар · код")
    save(figure, "04_top_products.png")
    show("8. Диаграммы", ", ".join(p.name for p in sorted(CHARTS.glob("*.png"))))


def advanced_analysis(wide, products, customers):
    revenue = wide.groupby("product_id")["Выручка"].sum()
    abc = products[["product_id", "Наименование"]].merge(revenue, on="product_id", how="left")
    abc["Выручка"] = abc["Выручка"].fillna(0)
    abc = abc.sort_values(["Выручка", "product_id"], ascending=[False, True]).reset_index(drop=True)
    abc["Доля"] = abc["Выручка"] / abc["Выручка"].sum()
    abc["Накопленная_доля"] = abc["Доля"].cumsum()
    # Строго по ТЗ: класс задаётся конечной накопленной долей строки.
    abc["ABC"] = np.select([abc["Накопленная_доля"] <= .80,
                              abc["Накопленная_доля"] <= .95], ["A", "B"], default="C")

    known = wide.loc[wide["customer_id"].notna()].copy()
    snapshot = wide["Дата"].max() + pd.Timedelta(days=1)
    rfm = known.groupby("customer_id").agg(
        Последняя_покупка=("Дата", "max"), Frequency=("order_id", "nunique"),
        Monetary=("Выручка", "sum"),
    )
    rfm["Recency"] = (snapshot - rfm["Последняя_покупка"]).dt.days
    # Пять групп по процентильным рангам. Равные значения не разделяем.
    for metric, score, ascending in [("Recency", "R", False), ("Frequency", "F", True), ("Monetary", "M", True)]:
        rfm[score] = np.ceil(rfm[metric].rank(pct=True, method="average", ascending=ascending) * 5).clip(1, 5).astype(int)
    rfm["RFM"] = rfm["R"].astype(str) + rfm["F"].astype(str) + rfm["M"].astype(str)
    rfm["Лучшие"] = rfm[["R", "F", "M"]].ge(4).all(axis=1)
    rfm = rfm.reset_index().merge(customers[["customer_id", "ФИО"]], on="customer_id", validate="one_to_one")
    rfm = rfm.sort_values(["Лучшие", "Monetary"], ascending=False)

    # Когорта — месяц регистрации, знаменатель — ВСЕ зарегистрированные
    # клиенты когорты, включая не совершивших покупку. Один клиент в месяц
    # учитывается один раз. Отрицательный возраст когорты исключаем только
    # из когортного анализа, сохраняя продажи в остальных метриках.
    registrations = customers.assign(Когорта=customers["Дата_регистрации"].dt.to_period("M"))
    cohort_sizes = registrations.groupby("Когорта")["customer_id"].nunique()
    invalid_cohort = int((known["Дата"] < known["Дата_регистрации"]).sum())
    eligible = known.loc[known["Дата"] >= known["Дата_регистрации"]].copy()
    eligible["Когорта"] = eligible["Дата_регистрации"].dt.to_period("M")
    eligible["Период"] = eligible["Дата"].dt.to_period("M")
    eligible["Возраст"] = eligible["Период"].astype("int64") - eligible["Когорта"].astype("int64")
    start = wide["Дата"].min().to_period("M")
    end = wide["Дата"].max().to_period("M")
    ages = range(end.ordinal - cohort_sizes.index.min().ordinal + 1)
    counts = eligible.groupby(["Когорта", "Возраст"])["customer_id"].nunique().unstack(fill_value=0)
    counts = counts.reindex(index=cohort_sizes.index, columns=ages, fill_value=0).astype(float)
    for cohort in counts.index:
        for age in counts.columns:
            if not start <= cohort + age <= end:
                counts.loc[cohort, age] = np.nan
    retention = counts.div(cohort_sizes, axis=0)
    retention.index = retention.index.astype(str)
    retention.columns = [f"М{age}" for age in retention.columns]
    retention.insert(0, "Клиентов_в_когорте", cohort_sizes.to_numpy())
    retention.index.name = "Когорта"
    show("10.1. ABC-анализ", abc)
    show(f"10.2. RFM на дату {snapshot:%Y-%m-%d}, первые 10 клиентов", rfm.head(10))
    show("Лучшие клиенты RFM", rfm.loc[rfm["Лучшие"]])
    show("10.3. Удержание по месяцу регистрации (пусто — вне наблюдения)", retention)
    show("Заказы до даты регистрации, исключены только из когорт", invalid_cohort)
    return abc, rfm, retention, invalid_cohort, snapshot


def make_conclusions(wide, by_category, by_channel, by_city, by_segment,
                     linked, rate, monthly, best, worst, seasonality, abc, rfm, invalid_cohort):
    revenue = wide["Выручка"].sum()
    average = revenue / wide["order_id"].nunique()
    leader = by_category.index[0]
    city = by_city.drop(index="Не указан", errors="ignore").index[0]
    segment = by_segment.drop(index="Не указан", errors="ignore").index[0]
    online_share = by_channel.loc["Онлайн", "Выручка"] / revenue
    anonymous = wide.loc[wide["customer_id"].isna()]
    refunded = linked["Возвращённая_выручка"].sum()
    a_items = abc.loc[abc["ABC"].eq("A")]
    return {
        "Блок 4": f"Выручку по категориям возглавляют «{leader}» ({by_category.iloc[0]['Выручка'] / 1e6:.2f} млн ₽). "
                  f"На онлайн приходится {online_share:.1%}. В среднем один заказ приносил {average:,.2f} ₽.",
        "Блок 5": f"По выручке среди указанных городов на первом месте {city}, среди сегментов — {segment}. "
                  f"У {len(anonymous)} заказов нет идентификатора клиента. Эти продажи дали {anonymous['Выручка'].sum() / 1e6:.2f} млн ₽.",
        "Блок 6": f"Хотя бы один возврат относится к {rate:.2%} заказов. "
                  f"Оценка стоимости возвращённых позиций по фактической цене со скидкой — {refunded / 1e6:.2f} млн ₽. "
                  f"После вычета остаётся {(revenue - refunded) / 1e6:.2f} млн ₽.",
        "Блок 7": f"Пик продаж пришёлся на {best:%Y-%m}, минимум на {worst:%Y-%m}. {seasonality}",
        "Блок 10": f"По накопленной доле {len(a_items)} позиций попали в A и принесли {a_items['Доля'].sum():.1%} выручки. "
                   f"RFM ≥ 4 по каждой оценке у {int(rfm['Лучшие'].sum())} клиентов. "
                   f"В удержании используются когорты регистрации. {invalid_cohort} покупок до регистрации исключены из этой части расчёта.",
    }


def export_report(tables):
    report = BASE / "otchet.xlsx"
    with pd.ExcelWriter(report, engine="openpyxl") as writer:
        for name, table in tables.items():
            table.to_excel(writer, sheet_name=name, index=False)
    book = load_workbook(report)
    header_fill = PatternFill("solid", fgColor="21433C")
    stripe = PatternFill("solid", fgColor="EDF4F0")
    leader_fill = PatternFill("solid", fgColor="F2DACB")
    line = Side(style="thin", color="CBDDD5")
    for sheet in book:
        sheet.sheet_view.showGridLines = False
        sheet.freeze_panes = "B2" if sheet.title == "Когорты" else "A2"
        sheet.auto_filter.ref = sheet.dimensions
        sheet.row_dimensions[1].height = 32
        headers = {cell.column: str(cell.value) for cell in sheet[1]}
        for cell in sheet[1]:
            cell.fill = header_fill
            cell.font = Font(name="Calibri", size=10, color="FFFFFF", bold=True)
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = Border(bottom=line)
        for row in sheet.iter_rows(min_row=2):
            sheet.row_dimensions[row[0].row].height = 22
            for cell in row:
                cell.font = Font(name="Calibri", size=10, color="243931")
                cell.alignment = Alignment(vertical="center", horizontal="right" if isinstance(cell.value, (int, float)) else "left")
                if cell.row % 2 == 0:
                    cell.fill = stripe
                label = headers[cell.column]
                if label in {"Выручка", "Прибыль", "Средний_чек", "Monetary", "Возвращённая_выручка", "Среднее_3_месяца"} or (sheet.title == "Категория и канал" and cell.column > 1):
                    cell.number_format = MONEY
                elif label in {"Средняя_скидка", "Доля", "Накопленная_доля"} or (sheet.title == "Когорты" and label.startswith("М")):
                    cell.number_format = "0.0%"
                elif hasattr(cell.value, "year"):
                    cell.number_format = "yyyy-mm-dd"
                elif label.endswith("_id"):
                    cell.number_format = "0"
                elif isinstance(cell.value, (int, float)):
                    cell.number_format = "#,##0"
        for column in sheet.columns:
            letter = get_column_letter(column[0].column)
            label = str(column[0].value)
            if sheet.title == "Когорты" and label.startswith("М"):
                width = 10
            else:
                width = min(48, max(16, max(len(str(c.value or "")) for c in column) + 2))
            sheet.column_dimensions[letter].width = width
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.page_setup.orientation = "landscape"
        sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
        sheet.page_setup.fitToWidth = 1
        sheet.page_setup.fitToHeight = 0
        sheet.print_title_rows = "1:1"
    categories = book["По категориям"]
    for cell in categories[2]:
        cell.fill = leader_fill
        cell.font = Font(name="Calibri", size=10, bold=True, color="243931")
    # На сводке показатели имеют разные единицы, форматы задаём явно.
    summary = book["Сводка"]
    for row in summary.iter_rows(min_row=2):
        metric = str(row[0].value)
        if "доля" in metric.lower() or "маржа" in metric.lower():
            row[1].number_format = "0.0%"
        elif "руб." in metric:
            row[1].number_format = MONEY
    summary.column_dimensions["A"].width = 59
    summary.column_dimensions["B"].width = 32
    notes = book["Выводы"]
    notes.column_dimensions["A"].width = 16
    notes.column_dimensions["B"].width = 115
    for row in notes.iter_rows(min_row=2):
        row[1].alignment = Alignment(wrap_text=True, vertical="center")
        notes.row_dimensions[row[0].row].height = 62
    cohorts = book["Когорты"]
    cohorts.conditional_formatting.add(
        f"C2:{get_column_letter(cohorts.max_column)}{cohorts.max_row}",
        ColorScaleRule(start_type="num", start_value=0, start_color="FFFFFF",
                       end_type="num", end_value=1, end_color="74A88D"),
    )
    book.save(report)
    show("Блок 9. Excel-отчёт сохранён", report.name)
    return report


def main():
    orders, customers, returns, products, suppliers = load_data()
    orders, customers, products, audit = clean_data(orders, customers, products)
    sales = add_features(orders, products)
    by_category, by_channel, average_check = aggregate_sales(sales)
    wide, by_city, by_segment = join_customers(sales, customers)
    pivot, linked, return_category, reasons, top_returns, rate, unmatched = analyze_returns(wide, returns)
    monthly, best, worst, seasonality = analyze_months(wide)
    top_products = wide.groupby(["product_id", "Наименование"], as_index=False).agg(
        Выручка=("Выручка", "sum"), Прибыль=("Прибыль", "sum"), Заказы=("order_id", "nunique")
    ).sort_values("Выручка", ascending=False)
    create_charts(by_category, by_channel, monthly, top_products)
    abc, rfm, cohorts, invalid_cohort, snapshot = advanced_analysis(wide, products, customers)
    conclusions = make_conclusions(wide, by_category, by_channel, by_city, by_segment,
                                   linked, rate, monthly, best, worst, seasonality, abc, rfm, invalid_cohort)
    for title, text in conclusions.items():
        show(f"Вывод — {title}", text)
    (BASE / "conclusions.md").write_text(
        "\n\n".join(f"## {title}\n\n{text}" for title, text in conclusions.items()) + "\n", encoding="utf-8"
    )
    total = wide["Выручка"].sum()
    profit = wide["Прибыль"].sum()
    returned = linked["Возвращённая_выручка"].sum()
    summary = pd.DataFrame([
        ("Период", f"{wide['Дата'].min():%d.%m.%Y} — {wide['Дата'].max():%d.%m.%Y}"),
        ("Заказов после очистки", wide["order_id"].nunique()),
        ("Клиентов в справочнике", len(customers)),
        ("Выручка до возвратов, руб.", total),
        ("Прибыль до возвратов, руб.", profit),
        ("Валовая маржа", profit / total),
        ("Средний чек, руб.", average_check),
        ("Заказов с возвратом", linked["order_id"].nunique()),
        ("Доля заказов с возвратом", rate),
        ("Стоимость возвращённых единиц, руб.", returned),
        ("Выручка за вычетом возвратов, руб.", total - returned),
        ("Категория-лидер", by_category.index[0]),
        ("Лучший месяц", best.strftime("%Y-%m")),
        ("Худший месяц", worst.strftime("%Y-%m")),
        ("Заказов без клиента", int(wide["customer_id"].isna().sum())),
        ("Возвратов без действительного заказа", unmatched),
        ("Дата расчёта RFM", snapshot.strftime("%Y-%m-%d")),
        ("Заказов до регистрации, только вне когорт", invalid_cohort),
    ], columns=["Показатель", "Значение"])
    tables = {
        "Сводка": summary,
        "По категориям": by_category.reset_index(),
        "По месяцам": monthly.rename_axis("Месяц").reset_index(),
        "Топ товаров": top_products,
        "Каналы": by_channel.reset_index(),
        "Города": by_city.reset_index(),
        "Сегменты": by_segment.reset_index(),
        "Категория и канал": pivot.reset_index(),
        "Возвраты категорий": return_category.reset_index(),
        "Причины возвратов": reasons.reset_index(),
        "Топ возвратов": top_returns.reset_index(),
        "ABC": abc, "RFM": rfm, "Когорты": cohorts.reset_index(),
        "Очистка": audit,
        "Выводы": pd.DataFrame(conclusions.items(), columns=["Блок", "Вывод"]),
    }
    # Проверки сверяют результаты между собой, а не подставляют ответы ТЗ.
    for table in (by_category, by_channel, by_city, by_segment, monthly, top_products, abc):
        if not np.isclose(table["Выручка"].sum(), total):
            raise AssertionError("Не сошлась выручка одной из группировок")
    if not np.isclose(pivot.to_numpy().sum(), total):
        raise AssertionError("Не сошлась сводная Категория × Канал")
    if not cohorts.iloc[:, 1:].stack().dropna().between(0, 1).all():
        raise AssertionError("Удержание вышло за диапазон 0–100%")
    report = export_report(tables)
    show("Итоговая сводка", summary)
    return {"wide": wide, "tables": tables, "report": report}


if __name__ == "__main__":
    main()
