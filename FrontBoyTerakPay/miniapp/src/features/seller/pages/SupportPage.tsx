/**
 * Murojaatlar (37-bo'lim).
 *
 * Sotuvchi uchun yagona rasmiy aloqa kanali.
 * Zamonaviy, ko'rkam va ixcham fintech dizayn tizimida to'liq qayta loyihalangan.
 */

import { useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { paths, sellerApi } from "@/features/seller/api";
import { SellerBrandHeader } from "@/features/seller/components/SellerBrandHeader";
import { Page } from "@/features/seller/components/SellerShell";
import { useSeller } from "@/features/seller/SellerContext";
import "@/features/seller/support/support.css";
import type { SupportMeta, TicketRow } from "@/features/seller/types";
import { usePagedList } from "@/features/collector/usePagedList";
import { formatDateTime } from "@/shared/lib/format";
import { useAction, useResource } from "@/shared/lib/useResource";
import { haptic } from "@/shared/telegram/webapp";
import { Button } from "@/shared/ui/primitives";
import { Sheet } from "@/shared/ui/sheet";
import { Icon, type IconName } from "@/shared/ui/icons";
import { InlineError, ListSkeleton, RetryState } from "@/shared/ui/states";

const FILTERS = [
  { value: "open", label: "Faol", hasDot: true },
  { value: "", label: "Barchasi", hasDot: false },
  { value: "CLOSED", label: "Yopilgan", hasDot: false },
];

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

const DEFAULT_CATEGORIES = [
  { value: "PAYMENT", label: "To'lov bo'yicha", icon: "card" as IconName, tone: "green" as const },
  { value: "DEBT", label: "Qarzdorlik", icon: "alert-circle" as IconName, tone: "coral" as const },
  { value: "MARKET_PLACE", label: "Savdo joyi", icon: "store" as IconName, tone: "blue" as const },
  { value: "CONTRACT", label: "Shartnoma", icon: "receipt" as IconName, tone: "blue" as const },
  { value: "COLLECTOR", label: "Pattachi", icon: "user" as IconName, tone: "orange" as const },
  { value: "TECHNICAL", label: "Texnik muammo", icon: "sliders" as IconName, tone: "gray" as const },
  { value: "SUGGESTION", label: "Taklif", icon: "help" as IconName, tone: "green" as const },
  { value: "OTHER", label: "Boshqa savol", icon: "mail" as IconName, tone: "gray" as const },
];

function getCategoryInfo(cat?: string) {
  if (!cat) return { label: "Murojaat", icon: "mail" as IconName, tone: "gray" as const };
  return CATEGORY_MAP[cat] ?? { label: cat, icon: "mail" as IconName, tone: "gray" as const };
}

function getStatusBadge(status: string) {
  switch (status) {
    case "OPEN":
    case "SUBMITTED":
      return { label: "Jarayonda", className: "open" };
    case "IN_REVIEW":
      return { label: "Ko'rilmoqda", className: "in_review" };
    case "ANSWERED":
      return { label: "Javob berildi", className: "answered" };
    case "CLOSED":
    case "RESOLVED":
      return { label: "Yopilgan", className: "closed" };
    default:
      return { label: status, className: "closed" };
  }
}

export function SellerSupportPage() {
  const { contract } = useSeller();
  const [status, setStatus] = useState("open");
  const [creating, setCreating] = useState(false);

  const path = useMemo(() => paths.support({ status }), [status]);
  const list = usePagedList<TicketRow>(path);
  const meta = useResource<SupportMeta>(creating ? paths.supportMeta() : null);

  const [category, setCategory] = useState("");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [attachShop, setAttachShop] = useState(true);

  const create = useAction(async () => {
    const ticket = await sellerApi.createTicket({
      category,
      subject,
      body,
      contract,
      attach_shop: attachShop,
    });
    haptic("success");
    setCreating(false);
    setCategory("");
    setSubject("");
    setBody("");
    list.reload();
    return ticket;
  });

  const availableCategories = useMemo(() => {
    if (meta.data?.categories && meta.data.categories.length > 0) {
      return meta.data.categories.map((c) => {
        const info = getCategoryInfo(c.value);
        return {
          value: c.value,
          label: c.label || info.label,
          icon: info.icon,
          tone: info.tone,
        };
      });
    }
    return DEFAULT_CATEGORIES;
  }, [meta.data?.categories]);

  return (
    <Page
      title="Murojaatlar"
      header={<SellerBrandHeader />}
    >
      <div className="seller-support-theme">
        {/* 1. Support Hero Banner */}
        <section className="support-hero" aria-labelledby="support-hero-title">
          <svg className="support-hero-leaf support-hero-leaf--1" viewBox="0 0 32 32" fill="none" aria-hidden="true">
            <ellipse cx="12" cy="16" rx="10" ry="14" fill="rgba(255,255,255,.08)" transform="rotate(-22 12 16)" />
          </svg>
          <svg className="support-hero-leaf support-hero-leaf--2" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <ellipse cx="12" cy="12" rx="8" ry="10" fill="rgba(255,255,255,.06)" transform="rotate(18 12 12)" />
          </svg>
          <div className="support-hero-glow" aria-hidden="true" />

          <div className="support-hero-content">
            <span className="support-hero-badge">
              <Icon name="shield" size={11} />
              <span>Rasmiy aloqa kanali</span>
            </span>
            <h1 id="support-hero-title" className="support-hero-title">
              Murojaatlar
            </h1>
            <p className="support-hero-subtitle">
              Savol, taklif yoki muammolar bo'yicha bozor ma'muriyatiga to'g'ridan-to'g'ri yozing.
            </p>
          </div>

          <div className="support-hero-art" aria-hidden="true">
            <div className="support-hero-art-icon">
              <Icon name="mail" size={28} />
            </div>
            <span className="support-hero-art-pulse" />
          </div>
        </section>

        {/* 2. New Ticket CTA Button */}
        <div className="support-cta-wrap">
          <button
            type="button"
            className="support-new-btn"
            onClick={() => {
              haptic("light");
              setCreating(true);
            }}
          >
            <Icon name="plus" size={18} />
            <span>Yangi murojaat yaratish</span>
            <Icon name="arrow-right" size={16} />
          </button>
        </div>

        {/* 3. Filter Segmented Tabs */}
        <nav className="support-filter-bar" aria-label="Murojaatlar filtri">
          {FILTERS.map((f) => {
            const isActive = status === f.value;
            return (
              <button
                key={f.value}
                type="button"
                className={`support-filter-tab ${isActive ? "is-active" : ""}`}
                onClick={() => {
                  haptic("light");
                  setStatus(f.value);
                }}
              >
                {f.hasDot ? <span className="support-tab-dot" aria-hidden="true" /> : null}
                <span>{f.label}</span>
              </button>
            );
          })}
        </nav>

        {/* 4. Ticket Content List */}
        {list.loading && list.items.length === 0 ? (
          <ListSkeleton rows={3} />
        ) : list.error ? (
          <RetryState
            description={list.error.message}
            requestId={list.error.requestId}
            code={list.error.code}
            status={list.error.status}
            onRetry={list.reload}
          />
        ) : list.items.length === 0 ? (
          <div className="support-empty-state">
            <div className="support-empty-icon">
              <Icon name="mail" size={28} />
            </div>
            <h2 className="support-empty-title">
              {status === "open"
                ? "Faol murojaatlar yo'q"
                : status === "CLOSED"
                  ? "Yopilgan murojaatlar yo'q"
                  : "Murojaat yo'q"}
            </h2>
            <p className="support-empty-desc">
              Savolingiz, taklif yoki muammoingiz bo'lsa, yangi murojaat yaratib ma'muriyatga yuboring.
            </p>
            <button
              type="button"
              className="support-new-btn"
              style={{ maxWidth: 240, marginTop: 6 }}
              onClick={() => {
                haptic("light");
                setCreating(true);
              }}
            >
              <Icon name="plus" size={17} />
              <span>Yangi murojaat</span>
            </button>
          </div>
        ) : (
          <>
            <ul className="support-ticket-list" role="list">
              {list.items.map((ticket) => {
                const cat = getCategoryInfo(ticket.category);
                const stat = getStatusBadge(ticket.status);

                return (
                  <li key={ticket.public_id}>
                    <Link
                      to={`/seller/support/${ticket.public_id}`}
                      className="support-ticket-card"
                      onClick={() => haptic("light")}
                    >
                      <div className="support-ticket-top">
                        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                          <span className={`support-ticket-category ${cat.tone}`}>
                            <Icon name={cat.icon} size={12} />
                            <span>{cat.label}</span>
                          </span>
                          <span className="support-ticket-ref">{ticket.reference}</span>
                        </div>

                        <span className={`support-status-badge ${stat.className}`}>
                          <span className="support-status-dot" aria-hidden="true" />
                          <span>{stat.label}</span>
                        </span>
                      </div>

                      <h3 className="support-ticket-title">{ticket.subject}</h3>

                      <div className="support-ticket-bottom">
                        <div className="support-ticket-meta">
                          {ticket.market_place_code ? (
                            <span className="support-ticket-meta-item">
                              <Icon name="store" size={13} />
                              <span>{ticket.market_place_code}</span>
                            </span>
                          ) : null}
                          <span className="support-ticket-meta-item">
                            <Icon name="clock" size={13} />
                            <span>{formatDateTime(ticket.last_message_at)}</span>
                          </span>
                        </div>

                        <span className="support-ticket-arrow">
                          <span>Yozishma</span>
                          <Icon name="chevron-right" size={14} />
                        </span>
                      </div>
                    </Link>
                  </li>
                );
              })}
            </ul>

            {list.hasMore ? (
              <Button
                variant="secondary"
                loading={list.loadingMore}
                onClick={() => void list.loadMore()}
              >
                Yana yuklash
              </Button>
            ) : null}
          </>
        )}
      </div>

      {/* 5. Create Ticket Bottom Sheet */}
      <Sheet
        open={creating}
        onClose={() => setCreating(false)}
        dismissable={!create.pending}
        title="Yangi murojaat yo'llash"
        footer={
          <>
            {create.error ? (
              <InlineError
                message={create.error.message}
                requestId={create.error.requestId}
                code={create.error.code}
                status={create.error.status}
              />
            ) : null}
            <Button
              disabled={!category || subject.trim().length < 3 || body.trim().length < 3}
              loading={create.pending}
              onClick={() => void create.run()}
            >
              Murojaatni yuborish
            </Button>
          </>
        }
      >
        <div className="support-sheet-wrap">
          {/* Category Picker */}
          <div className="support-field-group">
            <span className="support-field-label">
              <span>Mavzu turini tanlang</span>
              <span className="support-field-counter">* majburiy</span>
            </span>
            <div className="support-category-grid" role="radiogroup" aria-label="Murojaat mavzusi">
              {availableCategories.map((opt) => {
                const isSelected = category === opt.value;
                return (
                  <button
                    key={opt.value}
                    type="button"
                    className={`support-category-pill ${isSelected ? "is-selected" : ""}`}
                    role="radio"
                    aria-checked={isSelected}
                    onClick={() => {
                      haptic("light");
                      setCategory(opt.value);
                    }}
                  >
                    <span className="support-category-pill-icon">
                      <Icon name={opt.icon} size={15} />
                    </span>
                    <span>{opt.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Subject Field */}
          <div className="support-field-group">
            <label htmlFor="support-subject-input" className="support-field-label">
              <span>Mavzu sarlavhasi</span>
              <span className="support-field-counter">{subject.length}/160</span>
            </label>
            <input
              id="support-subject-input"
              value={subject}
              onChange={(event) => setSubject(event.target.value)}
              maxLength={160}
              placeholder="Masalan: Kunlik to'lov kvitansiyasi bo'yicha"
              className="support-input"
            />
          </div>

          {/* Body Field */}
          <div className="support-field-group">
            <label htmlFor="support-body-input" className="support-field-label">
              <span>Murojaat matni</span>
              <span className="support-field-counter">{body.length}/4000</span>
            </label>
            <textarea
              id="support-body-input"
              value={body}
              onChange={(event) => setBody(event.target.value)}
              rows={4}
              maxLength={4000}
              placeholder="Muammo yoki savolingizni batafsil tushuntiring..."
              className="support-textarea"
            />
          </div>

          {/* Attach Shop Toggle Card */}
          <div
            className="support-toggle-card"
            onClick={() => {
              haptic("light");
              setAttachShop((prev) => !prev);
            }}
            role="checkbox"
            aria-checked={attachShop}
            tabIndex={0}
          >
            <div className="support-toggle-left">
              <span className="support-toggle-icon">
                <Icon name="store" size={17} />
              </span>
              <div className="support-toggle-copy">
                <span className="support-toggle-title">Savdo joyimni biriktirish</span>
                <span className="support-toggle-sub">Do'kon va shartnoma raqami ilova qilinadi</span>
              </div>
            </div>
            <div className={`support-toggle-switch ${attachShop ? "is-active" : ""}`} aria-hidden="true">
              <span className="support-toggle-knob" />
            </div>
          </div>
        </div>
      </Sheet>
    </Page>
  );
}

