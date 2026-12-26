from dataclasses import dataclass, asdict

@dataclass
class Niche:
    name: str
    demand: float
    competition: float
    production_ease: float
    monetization: float
    evergreen: float

    def score(self):
        return round(self.demand * .28 + (10-self.competition) * .18 +
                     self.production_ease * .20 + self.monetization * .22 +
                     self.evergreen * .12, 2)

    def to_dict(self):
        result = asdict(self)
        result["score"] = self.score()
        return result

# Начальные гипотезы. Значения не являются результатами исследования рынка.
CANDIDATE_NICHES = [
    Niche("Практические инструкции и цифровые инструменты", 7, 5, 9, 7, 9),
    Niche("Технологии и искусственный интеллект", 9, 8, 8, 8, 7),
    Niche("Истории, факты и научпоп", 8, 7, 7, 5, 8),
    Niche("Карьера и навыки для работы", 7, 6, 8, 8, 9),
    Niche("Хобби и узкие сообщества", 6, 5, 8, 6, 8),
]

def rank_niches():
    return sorted(CANDIDATE_NICHES, key=lambda item: item.score(), reverse=True)
