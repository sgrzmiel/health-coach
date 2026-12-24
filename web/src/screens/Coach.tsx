import { t } from "../i18n";
import { useEffect, useRef, useState } from "react";
import { api, type ImagePayload, type Meal, type Message } from "../api";
import { int, shortDate } from "../format";
import { MealSheet } from "../shared";
import { errorText, Icon, Loading, useLoad } from "../ui";

const PROMPTS = [t("Co dziś trenować?"), t("Ile mogę jeszcze zjeść?"), t("Co na kolację z dużą ilością białka?"), t("Waga stoi — dlaczego?")];

/** Re-encode to JPEG with the longer side <= 1600 px (also strips EXIF/location). */
async function downscale(file: File): Promise<{ payload: ImagePayload; preview: string }> {
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    const k = Math.min(1, 1600 / Math.max(img.naturalWidth, img.naturalHeight));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(img.naturalWidth * k);
    canvas.height = Math.round(img.naturalHeight * k);
    canvas.getContext("2d")!.drawImage(img, 0, 0, canvas.width, canvas.height);
    const preview = canvas.toDataURL("image/jpeg", 0.84);
    return { preview, payload: { media_type: "image/jpeg", data_base64: preview.split(",")[1] } };
  } finally {
    URL.revokeObjectURL(url);
  }
}

/** Paragraphs, bullet lists and **bold** only; never injects HTML. */
function Rich({ text }: { text: string }) {
  const bold = (s: string) => s.split(/\*\*(.+?)\*\*/g).map((part, i) => (i % 2 ? <b key={i}>{part}</b> : part));
  return (
    <>
      {text.split(/\n{2,}/).map((block, i) => {
        const lines = block.split("\n");
        return lines.every((l) => /^\s*[-*•] /.test(l))
          ? <ul key={i}>{lines.map((l, j) => <li key={j}>{bold(l.replace(/^\s*[-*•] /, ""))}</li>)}</ul>
          : <p key={i}>{lines.map((l, j) => <span key={j}>{j > 0 && <br />}{bold(l.replace(/^#+ /, ""))}</span>)}</p>;
      })}
    </>
  );
}

export default function Coach() {
  const chat = useLoad(api.chat);
  const [text, setText] = useState(() => localStorage.getItem("hc.chatDraft") ?? "");
  const [image, setImage] = useState<{ payload: ImagePayload; preview: string } | null>(null);
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [edit, setEdit] = useState<Meal | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const messages = chat.data?.messages ?? [];

  useEffect(() => { localStorage.setItem("hc.chatDraft", text); }, [text]);
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [messages.length, pending]);

  const send = async (value = text) => {
    const body = value.trim();
    if ((!body && !image) || pending != null) return;
    setPending(body || t("Zdjęcie")); setError(null); setText("");
    const attached = image;
    setImage(null);
    try {
      await api.send(body, attached?.payload);
      await chat.reload();
    } catch (e) {
      setError(errorText(e)); setText(body); setImage(attached);
    } finally {
      setPending(null);
    }
  };

  const pick = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    try { setImage(await downscale(file)); setError(null); }
    catch { setError(t("Nie udało się odczytać tego zdjęcia.")); }
  };

  return (
    <div className="coach">
      <h1>Coach</h1>
      {!chat.data ? <Loading error={chat.error} retry={chat.reload} /> : (
        <ol className="messages" aria-live="polite">
          {!messages.length && pending == null && (
            <li className="hello">
              <p><b>{t("Napisz, co zjadłeś, wyślij zdjęcie talerza albo zapytaj o trening.")}</b></p>
              <p className="muted">{t("Liczby liczy aplikacja, ja je tłumaczę. Gdy czegoś nie wiem, powiem.")}</p>
            </li>
          )}
          {messages.map((m: Message, i) => {
            const date = m.created_at.slice(0, 10);
            return (
              <li key={m.id} className={m.role}>
                {date !== messages[i - 1]?.created_at.slice(0, 10) && <div className="day-sep">{shortDate(date)}</div>}
                <div className="bubble">
                  {m.has_image && <span className="attached"><Icon name="camera" size={15} />{t("Zdjęcie")}</span>}
                  <Rich text={m.text} />
                </div>
                {m.meals.map((meal) => (
                  <button key={meal.id} className="meal-chip" onClick={() => setEdit(meal)}>
                    <Icon name="check" size={15} />
                    <span><b>{meal.name}</b><small>{int(meal.kcal)} kcal · {t("B")} {int(meal.protein_g)} g{meal.confidence === "low" ? ` · ${t("szacunek")}` : ""}</small></span>
                    <em>{t("Popraw")}</em>
                  </button>
                ))}
              </li>
            );
          })}
          {pending != null && (
            <>
              <li className="user"><div className="bubble"><p>{pending}</p></div></li>
              <li className="assistant"><div className="bubble typing" aria-label={t("Coach pisze")}><i /><i /><i /></div></li>
            </>
          )}
        </ol>
      )}
      <div ref={end} className="chat-end" />

      <div className="composer">
        {error && <p className="note" role="alert">{error}</p>}
        {!text && !image && (
          <div className="chips scroll">{PROMPTS.map((p) => <button key={p} className="chip" onClick={() => send(p)}>{p}</button>)}</div>
        )}
        {image && (
          <div className="preview"><img src={image.preview} alt={t("Załączone zdjęcie")} /><button className="icon-btn" onClick={() => setImage(null)} aria-label={t("Usuń zdjęcie")}><Icon name="close" size={16} /></button></div>
        )}
        <form onSubmit={(e) => { e.preventDefault(); void send(); }}>
          <label className="icon-btn" aria-label={t("Dodaj zdjęcie")}><Icon name="camera" /><input type="file" accept="image/*" onChange={pick} hidden /></label>
          <textarea rows={1} value={text} placeholder={t("Napisz do coacha")} aria-label={t("Wiadomość")}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void send(); } }} />
          <button className="icon-btn send" aria-label={t("Wyślij")} disabled={(!text.trim() && !image) || pending != null}><Icon name="send" size={20} /></button>
        </form>
      </div>
      {edit && <MealSheet meal={edit} onClose={() => setEdit(null)} onSaved={chat.reload} />}
    </div>
  );
}
