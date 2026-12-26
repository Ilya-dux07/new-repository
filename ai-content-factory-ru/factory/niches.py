from dataclasses import dataclass, asdict

@dataclass
class Niche:
    name: str
    demand: float
    competition: float
    production_ease: float
    monetization: float
    evergreen: float
    evidence_status: str = "hypothesis_only"

    def score(self):
        return round(self.demand * .28 + (10-self.competition) * .18 +
                     self.production_ease * .20 + self.monetization * .22 +
                     self.evergreen * .12, 2)

    def to_dict(self):
        result = asdict(self)
        result["score"] = self.score()
        result["score_warning"] = "Editorial hypothesis, not measured search volume or guaranteed reach."
        return result

# Scores are prioritization hypotheses, not Wordstat data or measured platform reach.
CANDIDATE_NICHES = [
    Niche("Цифровой быт: смартфоны, приложения и безопасность", 8, 6, 9, 8, 9),
    Niche("Выбор и совместимость бытовой электроники", 8, 7, 7, 9, 7),
    Niche("Практические инструкции для дома и быта", 7, 6, 8, 6, 8),
    Niche("Новости технологий и искусственного интеллекта", 8, 9, 7, 7, 5),
    Niche("Истории, факты и научпоп", 7, 8, 7, 5, 7),
]

def rank_niches():
    return sorted(CANDIDATE_NICHES, key=lambda item: item.score(), reverse=True)
