/**
 * Murojaat yozishmasi (Ticket Detail & Chat).
 *
 * Xabarlar tahrirlanmaydi va o'chirilmaydi — yozishma nizolarda dalil bo'lishi mumkin.
 * Minimal chat: kun ajratgichlari, bir muallifning ketma-ket xabarlari
 * guruhlanadi, yozish maydoni pastki menyu ustida yopishib turadi.
 */

import { useEffect, useMemo, useRef, useState } from "react";
import { useParams } from "react-router-dom";

import { paths, sellerApi } from "@/features/seller/api";
import { Page } from "@/features/seller/components/SellerShell";
import "@/features/seller/support/chat.css";
import type { TicketDetail } from "@/features/seller/types";
import { formatDate, formatDateTime, formatTime } from "@/shared/lib/format";
import { useAction, useResource } from "@/shared/lib/useResource";
import { haptic } from "@/shared/telegram/webapp";
import { Icon, type IconName } from "@/shared/ui/icons";
import { BlockSkeleton, InlineError, RetryState } from "@/shared/ui/states";

const CATEGORY_MAP: Record<
  string,
  { label: string; icon: IconName; tone: "green" | "coral" | "blue" | "orange" | "gray" }
> = {
  PAYMENT: { label: "To'lov bo'yicha", icon: "card", tone: "green" },
  DEBT: { label: "Qarzdorlik", icon: "alert-circle", tone: "coral" },
  MARKET_PLACE: { label: "Savdo joyi", icon: "store", tone: "blue" },
  CONTRACT: { label: "Shartnoma", icon: "receipt", tone: "blue" },
  COLLECTOR: { label: "Pattachi", icon: "user", tone: "orange" },
  TECHNICAL: { label: "Texnik muammo", icon: "sliders", tone: "gray" },
  SUGGESTION: { label: "Taklif", icon: "help", tone: "green" },
  OTHER: { label: "Boshqa savol", icon: "mail", tone: "gray" },
};

function getCategoryInfo(cat?: string) {
  if (!cat) return { label: "Murojaat", icon: "mail" as IconName, tone: "gray" as const };
  return CATEGORY_MAP[cat] ?? { label: cat, icon: "mail" as IconName, tone: "gray" as const };
}

/** Holat — sotuvchi tilida, bitta neytral nishon. */
function statusBadge(status: string) {
  switch (status) {
    case "OPEN":
    case "SUBMITTED":
      return { label: "Jarayonda", className: "is-open" };
    case "IN_REVIEW":
      return { label: "Ko'rilmoqda", className: "is-review" };
    case "ANSWERED":
      return { label: "Javob berildi", className: "is-answered" };
    default:
      return { label: "Yopilgan", className: "is-closed" };
  }
}

type Message = TicketDetail["messages"][number];

/** Kun ajratgichi va ketma-ket bir muallif xabarlarini guruhlash. */
function feedItems(messages: Message[]) {
  const items: Array<
    | { kind: "day"; key: string; label: string }
    | { kind: "msg"; key: string; message: Message; mine: boolean; first: boolean; last: boolean }
  > = [];
  let day = "";
  messages.forEach((message, index) => {
    const label = formatDate(message.created_at);
    const mine = message.author_role === "SELLER";
    const prev = messages[index - 1];
    const next = messages[index + 1];
    const dayChanged = label !== day;
    if (dayChanged) {
      day = label;
      items.push({ kind: "day", key: `d-${message.public_id}`, label });
    }
    const sameAsPrev = !dayChanged && prev && (prev.author_role === "SELLER") === mine
      && prev.author_label === message.author_label;
    const nextSameDay = next && formatDate(next.created_at) === label;
    const sameAsNext = nextSameDay && (next.author_role === "SELLER") === mine
      && next.author_label === message.author_label;
    items.push({ kind: "msg", key: message.public_id, message, mine, first: !sameAsPrev, last: !sameAsNext });
  });
  return items;
}

const MAX_LENGTH = 4000;

export function SellerTicketPage() {
  const { publicId = "" } = useParams();
  const ticket = useResource<TicketDetail>(paths.ticket(publicId));
  const [reply, setReply] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  const feedEnd = useRef<HTMLDivElement>(null);

  const send = useAction(async () => {
    const body = reply.trim();
    if (body.length < 2) return;
    haptic("light");
    const result = await sellerApi.replyTicket(publicId, { body });
    haptic("success");
    setReply("");
    ticket.reload();
    return result;
  });

  const data = ticket.data;
  const count = data?.messages.length ?? 0;
  const dock = useRef<HTMLDivElement>(null);
  const [dockHeight, setDockHeight] = useState(72);
  const [typing, setTyping] = useState(false);

  // Klaviatura ochiq — pastki menyu yashiriladi (html.kb-open), maydon
  // ekran tagiga tushadi. Sahifadan chiqqanda holat albatta tozalanadi.
  useEffect(() => {
    const root = document.documentElement;
    root.classList.toggle("kb-open", typing);
    if (!typing) return;
    // Zaxira: webview klaviatura bilan kichraymasa (ba'zi iOS), ko'rinadigan
    // oyna (visualViewport) bo'yicha maydonni klaviatura ustiga ko'taramiz.
    // Webview kichraysa farq 0 — hech narsa o'zgarmaydi.
    const viewport = window.visualViewport;
    const syncOffset = () => {
      if (!viewport) return;
      const offset = Math.max(0, window.innerHeight - viewport.height - viewport.offsetTop);
      root.style.setProperty("--kb-offset", `${Math.round(offset)}px`);
    };
    syncOffset();
    viewport?.addEventListener("resize", syncOffset);
    viewport?.addEventListener("scroll", syncOffset);
    // Klaviatura animatsiyasidan keyin — oxirgi xabar ko'rinib tursin.
    const timer = window.setTimeout(() => feedEnd.current?.scrollIntoView?.({ block: "end" }), 300);
    return () => {
      window.clearTimeout(timer);
      viewport?.removeEventListener("resize", syncOffset);
      viewport?.removeEventListener("scroll", syncOffset);
      root.style.removeProperty("--kb-offset");
    };
  }, [typing]);
  useEffect(() => () => document.documentElement.classList.remove("kb-open"), []);

  // Mahkamlangan maydon balandligi (matn o'sishi, xato xabari) — joy qoldiramiz.
  useEffect(() => {
    const el = dock.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => setDockHeight(el.offsetHeight));
    observer.observe(el);
    return () => observer.disconnect();
  }, [data?.is_open]);

  // Yangi xabar kelganda (yoki sahifa ochilganda) — oxirgi xabarga.
  useEffect(() => {
    if (count) feedEnd.current?.scrollIntoView?.({ block: "end" });
  }, [count, dockHeight]);

  // Matn maydoni matnga qarab o'sadi (maks. ~5 qator).
  useEffect(() => {
    const el = input.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 132)}px`;
  }, [reply]);

  const cat = getCategoryInfo(data?.category);
  const stat = data ? statusBadge(data.status) : null;
  const items = useMemo(() => feedItems(data?.messages ?? []), [data?.messages]);
  const canSend = reply.trim().length >= 2 && !send.pending;

  return (
    <Page
      title={data?.reference ?? "Murojaat"}
      back
      backTo="/seller/support"
      subtitle={cat.label}
      action={stat ? <span className={`tc-status ${stat.className}`}>{stat.label}</span> : null}
    >
      <div className="tc">
        {ticket.loading && !data ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <BlockSkeleton height={70} />
            <BlockSkeleton height={56} />
            <BlockSkeleton height={56} />
          </div>
        ) : ticket.error ? (
          <RetryState
            description={ticket.error.message}
            requestId={ticket.error.requestId}
            code={ticket.error.code}
            status={ticket.error.status}
            onRetry={ticket.reload}
          />
        ) : data ? (
          <>
            <section className="tc-summary" aria-label="Murojaat">
              <span className="tc-summary-icon" aria-hidden="true">
                <Icon name={cat.icon} size={19} />
              </span>
              <div className="tc-summary-copy">
                <h2 className="tc-summary-title">{data.subject}</h2>
                <p className="tc-summary-meta">
                  {[data.market_place_code, formatDateTime(data.created_at)].filter(Boolean).join(" · ")}
                </p>
              </div>
            </section>

            <ol className="tc-feed" role="log" aria-label="Xabarlar yozishmasi">
              {items.length === 0 ? <li className="tc-empty">Hali xabar yo'q</li> : null}
              {items.map((item) =>
                item.kind === "day" ? (
                  <li key={item.key} className="tc-day" aria-hidden="true">{item.label}</li>
                ) : (
                  <li
                    key={item.key}
                    className={`tc-row ${item.mine ? "is-mine" : "is-theirs"}${item.first ? " is-first" : ""}${item.last ? " is-last" : ""}`}
                  >
                    {!item.mine && item.first ? (
                      <span className="tc-author">
                        <span className="tc-avatar" aria-hidden="true"><Icon name="shield" size={12} /></span>
                        {item.message.author_label || "Bozor ma'muriyati"}
                      </span>
                    ) : null}
                    <div className="tc-bubble">
                      <span className="sr-only">{item.mine ? "Siz: " : `${item.message.author_label || "Bozor ma'muriyati"}: `}</span>
                      {item.message.body}
                      <time className="tc-time" dateTime={item.message.created_at}>
                        {formatTime(item.message.created_at)}
                      </time>
                    </div>
                  </li>
                ),
              )}
            </ol>
            <div ref={feedEnd} />

            {data.is_open ? (
              <>
                {/* Mahkamlangan yozish maydoni oxirgi xabarni to'smasin. */}
                <div style={{ height: dockHeight }} aria-hidden="true" />
                <div className="tc-dock" ref={dock}>
                  <div className="tc-dock-inner">
                    {send.error ? (
                      <div className="tc-error">
                        <InlineError
                          message={send.error.message}
                          requestId={send.error.requestId}
                          code={send.error.code}
                          status={send.error.status}
                        />
                      </div>
                    ) : null}
                    <form
                      className="tc-composer"
                      onSubmit={(event) => {
                        event.preventDefault();
                        if (canSend) void send.run();
                      }}
                    >
                      <div className="tc-composer-row">
                        <textarea
                          ref={input}
                          value={reply}
                          onChange={(event) => setReply(event.target.value)}
                          onFocus={() => setTyping(true)}
                          onBlur={() => setTyping(false)}
                          rows={1}
                          maxLength={MAX_LENGTH}
                          placeholder="Xabar yozing…"
                          aria-label="Javob xabari"
                          className="tc-input"
                          enterKeyHint="send"
                          onKeyDown={(event) => {
                            // Enter — yuborish, Shift+Enter — yangi qator.
                            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                              event.preventDefault();
                              if (canSend) void send.run();
                            }
                          }}
                        />
                        <button
                          type="submit"
                          className="tc-send"
                          disabled={!canSend}
                          aria-label={send.pending ? "Yuborilmoqda" : "Yuborish"}
                          // Bosilganda maydon fokusni yo'qotmasin — klaviatura yopilib-ochilmaydi.
                          onPointerDown={(event) => event.preventDefault()}
                        >
                          {send.pending ? (
                            <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white" aria-hidden="true" />
                          ) : (
                            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" aria-hidden="true">
                              <path d="M12 19V5m0 0-6 6m6-6 6 6" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
                            </svg>
                          )}
                        </button>
                      </div>
                      {reply.length > MAX_LENGTH - 500 ? (
                        <p className={`tc-counter${reply.length >= MAX_LENGTH ? " is-limit" : ""}`}>
                          {reply.length}/{MAX_LENGTH}
                        </p>
                      ) : null}
                    </form>
                  </div>
                </div>
              </>
            ) : (
              <p className="tc-closed">
                <Icon name="check-circle" size={16} />
                <span>Murojaat yopilgan. Yangi savol uchun yangi murojaat yuboring.</span>
              </p>
            )}
          </>
        ) : null}
      </div>
    </Page>
  );
}
