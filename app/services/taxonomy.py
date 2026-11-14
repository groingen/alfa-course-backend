"""Onboarding taxonomy from product specification v2.2 (sections 2-6).

Keys are the English labels of the supplied specification. Russian labels are back-translations:
the original Russian taxonomy file (`taxonomy.csv`) was not supplied, so they are not verified
catalog keys. The supplied catalog carries no topic/tag/industry columns; nothing here asserts
that a catalog item has a given topic, tag or industry.
"""

# need -> (Russian Q1 label, block 1 formats in specification terms, or None for no filter)
NEEDS = {
    "route": ("Понять, с чего начать", ("article", "glossary", "webinar")),
    "quick_answer": ("Быстрый ответ на конкретный вопрос", ("article", "glossary")),
    "tool": ("Готовый инструмент", ("document", "calculator", "template")),
    "learn": ("Системно разобраться в теме", ("course", "webinar", "podcast")),
    "unspecified": (None, None),
}

CLUSTERS = {
    "launch_start": "Запуск и регистрация",
    "taxes_law": "Налоги, учёт и право",
    "money": "Деньги и финансы",
    "marketing_sales": "Клиенты, маркетинг и продажи",
    "marketplaces": "Маркетплейсы и торговля",
    "team": "Команда и делегирование",
    "processes": "Процессы и автоматизация",
    "strategy": "Стратегия и рост",
}
# Topics of the "Other or not sure" answer belong to no selectable cluster.
OTHER = "other"

# (English label, Russian label, cluster, stage level)
TOPICS = (
    ("First steps", "Первые шаги", "launch_start", "L1"),
    ("Starting a business", "Открытие бизнеса", "launch_start", "L1"),
    ("Business registration", "Регистрация бизнеса", "launch_start", "L1"),
    ("Business structures", "Формы бизнеса", "launch_start", "L1"),
    ("Taxes", "Налоги", "taxes_law", "L2"),
    ("Taxes and laws", "Налоги и законы", "taxes_law", "L2"),
    ("Laws", "Законы", "taxes_law", "L2"),
    ("Finance", "Финансы", "money", "L2"),
    ("Finance and accounting", "Финансы и учёт", "money", "L2"),
    ("Marketing", "Маркетинг", "marketing_sales", "L3"),
    ("Marketing and sales", "Маркетинг и продажи", "marketing_sales", "L3"),
    ("Sales", "Продажи", "marketing_sales", "L3"),
    ("Sales and negotiation", "Продажи и переговоры", "marketing_sales", "L3"),
    ("Customer service", "Клиентский сервис", "marketing_sales", "L3"),
    ("Communications", "Коммуникации", "marketing_sales", "L3"),
    ("Marketplaces", "Маркетплейсы", "marketplaces", "L3"),
    ("Retail", "Розничная торговля", "marketplaces", "L3"),
    ("Team management", "Управление командой", "team", "L3"),
    ("Leadership", "Лидерство", "team", "L3"),
    ("Soft skills in IT", "Soft skills в IT", "team", "L4"),
    ("Operations", "Операционная деятельность", "processes", "L3"),
    ("AI and automation", "ИИ и автоматизация", "processes", "L3"),
    ("Technologies", "Технологии", "processes", "L3"),
    ("IT", "IT", "processes", "L2"),
    ("Strategy and business models", "Стратегия и бизнес-модели", "strategy", "L4"),
    ("Franchising", "Франчайзинг", "strategy", "L4"),
    ("Business abroad", "Бизнес за рубежом", "strategy", "L4"),
    ("Professional development", "Профессиональное развитие", "strategy", "L4"),
    ("HoReCa", "HoReCa", OTHER, "L2"),
    ("Services", "Услуги", OTHER, "L2"),
    ("Personal experience", "Личный опыт", OTHER, "L2"),
    ("Lifestyle", "Лайфстайл", OTHER, "L2"),
)

TAGS = (
    ("Business registration", "Регистрация бизнеса", "launch_start", "L1"),
    ("Starting a business", "Открытие бизнеса", "launch_start", "L1"),
    ("Idea generation", "Генерация идей", "launch_start", "L1"),
    ("Choosing a niche", "Выбор ниши", "launch_start", "L1"),
    ("Choosing a tax regime", "Выбор налогового режима", "taxes_law", "L1"),
    ("Taxes and laws", "Налоги и законы", "taxes_law", "L2"),
    ("Drafting a contract", "Составление договора", "taxes_law", "L2"),
    ("Financial management", "Управление финансами", "money", "L2"),
    ("Financial analysis", "Финансовый анализ", "money", "L4"),
    ("Raising finance", "Привлечение финансирования", "money", "L2"),
    ("Product promotion", "Продвижение продукта", "marketing_sales", "L3"),
    ("Social media promotion", "Продвижение в социальных сетях", "marketing_sales", "L3"),
    ("Building a sales funnel", "Построение воронки продаж", "marketing_sales", "L3"),
    ("Defining the target audience", "Определение целевой аудитории", "marketing_sales", "L2"),
    ("Sales", "Продажи", "marketing_sales", "L3"),
    ("Working with CRM", "Работа с CRM", "marketing_sales", "L3"),
    ("Customer communication", "Общение с клиентами", "marketing_sales", "L3"),
    ("Negotiation", "Переговоры", "marketing_sales", "L3"),
    ("Creating a content strategy", "Создание контент-стратегии", "marketing_sales", "L3"),
    ("Building a personal brand", "Построение личного бренда", "marketing_sales", "L2"),
    ("Selling on marketplaces", "Продажи на маркетплейсах", "marketplaces", "L3"),
    ("Developing a product matrix", "Разработка товарной матрицы", "marketplaces", "L3"),
    ("Recruiting employees", "Подбор сотрудников", "team", "L3"),
    ("Employee motivation", "Мотивация сотрудников", "team", "L4"),
    ("Assigning tasks", "Постановка задач", "team", "L3"),
    ("Team management", "Управление командой", "team", "L4"),
    ("Labor market analysis", "Анализ рынка труда", "team", "L4"),
    ("Project management", "Управление проектами", "processes", "L3"),
    ("Working with data", "Работа с данными", "processes", "L3"),
    ("Data analysis", "Анализ данных", "processes", "L3"),
    ("Business development", "Развитие бизнеса", "strategy", "L4"),
    ("Choosing a franchise to buy", "Выбор франшизы для покупки", "strategy", "L4"),
    ("Goal setting", "Постановка целей", "strategy", "L4"),
    ("Risk management", "Управление рисками", "strategy", "L4"),
    ("Market analysis", "Анализ рынка", "strategy", "L2"),
)

LEVEL_STAGES = {
    "L1": frozenset({"idea"}),
    "L2": frozenset({"idea", "launch", "growth"}),
    "L3": frozenset({"launch", "growth"}),
    "L4": frozenset({"growth"}),
}

# Lookup is by (entity type, name): the topic and the tag "Team management" differ in level.
ENTITY_CLUSTER = {("topic", en): cluster for en, _, cluster, _ in TOPICS} | \
                 {("tag", en): cluster for en, _, cluster, _ in TAGS}
ENTITY_STAGES = {("topic", en): LEVEL_STAGES[level] for en, _, _, level in TOPICS} | \
                {("tag", en): LEVEL_STAGES[level] for en, _, _, level in TAGS}

# industry id -> (Russian label, adjacent industry ids)
INDUSTRIES = {
    "retail": ("Розничная торговля", ("ecom", "marketplace", "wholesale")),
    "ecom": ("Интернет-торговля", ("marketplace", "retail")),
    "marketplace": ("Маркетплейсы", ("ecom", "retail")),
    "wholesale": ("Оптовая торговля", ("manufacturing", "retail")),
    "services": ("Услуги", ("b2b", "retail")),
    "b2b": ("B2B", ("services", "finance_insurance")),
    "horeca": ("HoReCa", ("retail", "services")),
    "finance_insurance": ("Финансы и страхование", ("b2b", "services")),
    "accounting": ("Бухгалтерия", ("services", "b2b")),
    "manufacturing": ("Производство", ("wholesale", "transport_logistics")),
    "construction_real_estate": ("Строительство и недвижимость", ("manufacturing", "services")),
    "transport_logistics": ("Транспорт и логистика", ("wholesale", "manufacturing")),
}
INDUSTRY_BOOST = {"specific": 1.0, "adjacent": 0.5, "agnostic": 0.0, "unknown": 0.0}


def cluster_entities(cluster: str, kind: str) -> list[tuple[str, str]]:
    """(English, Russian) labels of a cluster's topics or tags, in specification order."""
    table = TOPICS if kind == "topic" else TAGS
    return [(en, ru) for en, ru, owner, _ in table if owner == cluster]
