"""نماذج البيانات المشتركة بين وحدات الفحص: الاحتمال (Finding) ودرجات الخطورة والثقة."""
from __future__ import annotations

from dataclasses import dataclass, field

# درجات الخطورة مرتبةً من الأعلى إلى الأدنى، ووزن كل درجة للترتيب.
SEVERITY_WEIGHT = {"critical": 4, "high": 3, "medium": 2, "info": 1}
SEVERITY_LABEL = {
    "critical": "حرج",
    "high": "مرتفع",
    "medium": "متوسط",
    "info": "معلومة",
}

# الثقة تعكس نوع الدليل: مرتفعة = دليل مباشر متكرر أو حالة قائمة على الملف نفسه.
CONFIDENCE_RANK = {"مرتفعة": 3, "متوسطة": 2, "منخفضة": 1}


@dataclass
class Finding:
    """احتمال واحد يعرضه التقرير مع أدلّته.

    المدخلات: معرّف ثابت (key)، وفئة الفحص، والخطورة، والثقة، ونص العنوان والشرح،
    وقائمة أدلّة نصّية، ونص الاقتراح. التقرير لا ينفّذ أي اقتراح بنفسه.
    """

    key: str
    category: str
    severity: str
    confidence: str
    title: str
    explanation: str
    suggestion: str
    evidence: list[str] = field(default_factory=list)
    # بيانات منظّمة يحتاجها وضع الإصلاح (fixes.py) ليبني إجراءه دون تحليل نص الدليل،
    # مثل اسم الملف في IFEO أو مسار قيمة التشغيل التلقائي. فارغة حين لا إصلاح آليًّا.
    fix_data: dict[str, str] = field(default_factory=dict)

    def sort_key(self) -> tuple:
        """مفتاح ترتيب: الخطورة أولًا ثم الثقة ثم العنوان للاستقرار."""
        return (-SEVERITY_WEIGHT.get(self.severity, 0), -CONFIDENCE_RANK.get(self.confidence, 0), self.title)
