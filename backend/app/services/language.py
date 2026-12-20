"""Which language to explain in: Malay or English, following the learner's own input.

Pure logic: standard library only, no model call. A learner writes the intended meaning
(or a grammar question) in Malay or English; hints and answers follow that language.
Malay is the default: the tutor is for Malaysian learners, so a tie or no clue means "ms".
"""
import re

# Common function words and everyday N5-topic words. Only words that are clearly one
# language or the other: words that look the same in both (e.g. "a", "me") are left out.
MALAY_WORDS = frozenset("""
saya aku anda awak kamu dia beliau kami kita mereka ini itu sini situ
yang dan atau tetapi tapi kerana sebab jika kalau supaya untuk dengan dari daripada
pada ke di kepada oleh dalam luar atas bawah antara
tidak tak bukan belum sudah telah sedang akan masih pernah boleh dapat mahu nak hendak
perlu harus mesti suka ada ialah adalah juga sahaja saja lagi sangat amat paling
apa apakah siapa bila bilakah mana manakah bagaimana mengapa kenapa berapa
makan minum pergi datang balik pulang tidur bangun baca membaca tulis menulis belajar
beli membeli jual lihat melihat tengok dengar mendengar cakap bercakap tinggal bekerja
kerja main bermain naik turun masuk keluar beri memberi minta tolong sila terima kasih
nasi air roti kopi teh susu buah sekolah rumah kedai pejabat kelas kereta bas kereta api
buku surat kawan cikgu guru pelajar ibu bapa emak ayah abang kakak adik keluarga
hari ini esok semalam pagi petang malam setiap minggu bulan tahun sekarang nanti tadi
besar kecil baru lama baik cantik mahal murah sejuk panas jauh dekat banyak sedikit
bahasa jepun melayu ayat perkataan partikel fungsi maksud makna bentuk kata kerja nama
contoh beza perbezaan guna menggunakan bermaksud betul salah
""".split())

ENGLISH_WORDS = frozenset("""
i you he she we they it my your his her our their this that these those
the an and or but because if so for with from of to in on at by into about
not no don't doesn't didn't isn't aren't can't won't never already will would can could
should must want like have has had do does did is am are was were be been being also only
very too more most what which who whom when where why how
eat eats ate drink drinks go goes went come comes came return sleep wake read reads write
writes study studies learn buy buys sell see sees saw look watch listen speak talk live
work works play plays get give gives take takes please thank thanks
rice water bread coffee tea milk fruit school home house shop store office class car bus
train book letter friend teacher student mother father brother sister family
today tomorrow yesterday morning afternoon evening night every week month year now later
big small new old good nice beautiful expensive cheap cold hot far near many much little
language japanese english malay sentence word particle function meaning mean means form
verb noun example difference between use using correct wrong
""".split())

WORD = re.compile(r"[a-z]+(?:'[a-z]+)?")


def detect(text):
    """'en' when the text has more English than Malay words, otherwise 'ms'."""
    words = WORD.findall((text or "").lower())
    malay = sum(word in MALAY_WORDS for word in words)
    english = sum(word in ENGLISH_WORDS for word in words)
    return "en" if english > malay else "ms"


def resolve(explain_lang, text):
    """The language to explain in: the learner's choice, or detected from text when 'auto'."""
    if explain_lang in ("ms", "en"):
        return explain_lang
    return detect(text)
