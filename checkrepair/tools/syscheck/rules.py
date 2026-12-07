"""قواعد الأحداث المعروفة. كل قاعدة نمط يُطابَق على سجلّات System وApplication.

الهدف: ربط الأحداث الحرجة باحتمالات مسمّاة مع شرح واقتراح، لا تشخيص نهائي.
المطابقة: المزوّد (ProviderName) يحوي أحد الأجزاء، أو نص الرسالة يحوي أحد المقاطع،
وإن حُدّدت معرّفات أحداث فيجب أن يطابق المعرّف أيضًا.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EventRule:
    """قاعدة حدث: معرّف، فئة، خطورة، شرح، واقتراح، وشروط المطابقة."""

    rule_id: str
    category: str
    severity: str
    title: str
    explanation: str
    suggestion: str
    providers: tuple[str, ...] = ()
    message_terms: tuple[str, ...] = ()
    event_ids: tuple[int, ...] = ()


EVENT_RULES: tuple[EventRule, ...] = (
    EventRule(
        rule_id="nvlddmkm",
        category="driver",
        severity="high",
        title="سائق كرت الشاشة NVIDIA (nvlddmkm) توقّف واستُعيد",
        explanation=(
            "سائق الشاشة لم يستجب ضمن المهلة فأعاده ويندوز (TDR). يتكرر هذا عادةً مع "
            "سائق قديم أو فائق التسريع أو تغذية كهربائية غير مستقرة أو حرارة مرتفعة."
        ),
        suggestion=(
            "حدّث سائق NVIDIA من موقع الشركة الرسمي، أو ارجع إلى إصدار مستقر سابق إن بدأت "
            "المشكلة بعد التحديث. راقب الحرارة. (لم يُنفَّذ أي تغيير.)"
        ),
        providers=("nvlddmkm",),
    ),
    EventRule(
        rule_id="display-tdr",
        category="driver",
        severity="medium",
        title="انقطاع في مخرج الشاشة وإعادة تشغيل السائق (Display 4101)",
        explanation="مزوّد Display بالمعرّف 4101 يعني أن سائق العرض أُعيد تشغيله بعد توقفه.",
        suggestion="راجع سائق كرت الشاشة وكبل العرض والحرارة، ولا تعدّل شيئًا قبل موافقتك.",
        providers=("Display",),
        event_ids=(4101,),
    ),
    EventRule(
        rule_id="livekernel",
        category="kernel",
        severity="high",
        title="انهيار نواة حيّ مسجّل (LiveKernelEvent)",
        explanation=(
            "حدث LiveKernelEvent يسجّل تعطّل مكوّن في النواة دون أن يقع انهيار كامل (BSOD). "
            "غالبًا مرتبط بالرسوميات أو بتعريف جهاز."
        ),
        suggestion="ارجع إلى تفاصيل الحدث (الرمز الداخلي) وراجع تعريفات الرسوميات والعتاد.",
        providers=("LiveKernelEvent",),
    ),
    EventRule(
        rule_id="vboxnetlwf",
        category="driver",
        severity="medium",
        title="فلتر شبكة VirtualBox (VBoxNetLwf) مذكور في الأخطاء",
        explanation=(
            "خدمة VBoxNetLwf تُضيف فلتر شبكة إلى كرت الشبكة. أخطاؤها قد تُسقط الاتصال أو "
            "تتعارض مع برامج الشبكة الأخرى أو مع تحديثات ويندوز."
        ),
        suggestion="حدّث VirtualBox إلى إصدار يدعم نسختك من ويندوز، أو أوقف الشبكة الافتراضية إن لم تحتجها.",
        message_terms=("VBoxNetLwf",),
    ),
    EventRule(
        rule_id="kernel-power-41",
        category="power",
        severity="high",
        title="إعادة تشغيل أو إطفاء غير متوقّع (Kernel-Power 41)",
        explanation=(
            "النظام أُعيد تشغيله دون إغلاق نظيف. السبب الشائع: انقطاع كهرباء، أو انهيار نظام، "
            "أو تعطّل عتاد، أو زر الطاقة المضغوط."
        ),
        suggestion="راجع أحداث WHEA وnvlddmkm المجاورة زمنيًا؛ تحقّق من مزوّد الطاقة والحرارة.",
        providers=("Kernel-Power",),
        event_ids=(41,),
    ),
    EventRule(
        rule_id="whea",
        category="hardware",
        severity="high",
        title="أخطاء عتاد مبلَّغ عنها (WHEA-Logger)",
        explanation=(
            "WHEA تسجّل أخطاء يكشفها المعالج أو الذاكرة أو اللوحة الأم. تكرارها مؤشر قوي "
            "على عتاد غير مستقر، خصوصًا الذاكرة أو المعالج."
        ),
        suggestion="شغّل تشخيص الذاكرة، وراجع إعدادات التعزيز (XMP/EXPO)، وتحقّق من حرارة المعالج.",
        providers=("WHEA-Logger",),
    ),
    EventRule(
        rule_id="memory-diagnostic",
        category="memory",
        severity="high",
        title="نتيجة فحص الذاكرة في ويندوز تُظهر أخطاء",
        explanation="أداة تشخيص الذاكرة في ويندوز سجّلت نتائج، والمعرّف يحدد هل النتيجة سليمة أم لا.",
        suggestion="إن ظهرت أخطاء فاستبدل الوحدة المعنية أو اختبرها واحدة واحدة بعد موافقتك.",
        providers=("MemoryDiagnostic",),
    ),
    EventRule(
        rule_id="resource-exhaustion",
        category="memory",
        severity="medium",
        title="نفاد الذاكرة الافتراضية أو الفعلية (Resource-Exhaustion 2004)",
        explanation="النظام سجّل نفاد موارد الذاكرة، وهذا يسبب بطءً أو توقفًا لبعض البرامج.",
        suggestion="راجع البرامج التي تستهلك الذاكرة، وزِد ملف الصفحات إن لزم بعد موافقتك.",
        providers=("Resource-Exhaustion-Detector",),
        event_ids=(2004,),
    ),
    EventRule(
        rule_id="volsnap",
        category="disk",
        severity="medium",
        title="أخطاء نسخ الظل أو القرص (volsnap)",
        explanation="مكوّن نسخ الظل (volsnap) أبلغ عن فشل كتابة أو إنشاء نسخة، وقد يشير إلى قرص متعب.",
        suggestion="تحقّق من صحة القرص (SMART) ومساحته الحرة، وراجع خدمة النسخ الاحتياطي.",
        providers=("volsnap",),
    ),
    EventRule(
        rule_id="disk-io",
        category="disk",
        severity="high",
        title="أخطاء قراءة أو كتابة في القرص (disk)",
        explanation="معرّفات 7 و11 و51 و153 من مزوّد disk تعني أخطاء إدخال/إخراج على القرص.",
        suggestion="تحقّق من كبل القرص وسلامته ومن قراءاته الذكية قبل أي شيء آخر.",
        providers=("disk",),
        event_ids=(7, 11, 51, 153),
    ),
)
