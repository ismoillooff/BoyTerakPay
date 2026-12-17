import success from "@/assets/seller/home/seller-home-payment-success.webp";
import success2x from "@/assets/seller/home/seller-home-payment-success-2x.webp";
import due from "@/assets/seller/home/seller-home-payment-due.webp";
import due2x from "@/assets/seller/home/seller-home-payment-due-2x.webp";
import calendar from "@/assets/seller/home/seller-home-reminder-calendar.webp";
import calendar2x from "@/assets/seller/home/seller-home-reminder-calendar-2x.webp";
import market from "@/assets/seller/home/seller-home-market-stall.webp";
import market2x from "@/assets/seller/home/seller-home-market-stall-2x.webp";
import marketScene from "@/assets/seller/home/seller-home-market-scene.png";
import receiptGreen from "@/assets/seller/home/seller-home-receipt-green.png";
import receiptRed from "@/assets/seller/home/seller-home-receipt-red.png";
import calendarAlert from "@/assets/seller/home/seller-home-reminder-calendar-alert.png";

const assets = {
  success: { src: success, large: success2x, width: 400, height: 400 },
  due: { src: due, large: due2x, width: 400, height: 400 },
  calendar: { src: calendar, large: calendar2x, width: 300, height: 300 },
  market: { src: market, large: market2x, width: 400, height: 290 },
  marketScene: { src: marketScene, large: marketScene, width: 420, height: 328 },
  receiptSuccess: { src: receiptGreen, large: receiptGreen, width: 306, height: 328 },
  receiptAlert: { src: receiptRed, large: receiptRed, width: 338, height: 328 },
  calendarAlert: { src: calendarAlert, large: calendarAlert, width: 212, height: 328 },
};

export type IllustrationKind = keyof typeof assets;

export function Illustration({ kind, className = "", eager = false }: {
  kind: IllustrationKind; className?: string; eager?: boolean;
}) {
  const asset = assets[kind];
  return (
    <img
      src={asset.src}
      srcSet={`${asset.src} ${asset.width}w, ${asset.large} ${asset.width * 2}w`}
      sizes={kind === "calendar" || kind === "calendarAlert" ? "96px" : kind === "market" ? "190px" : kind === "marketScene" ? "248px" : "150px"}
      width={asset.width}
      height={asset.height}
      alt=""
      aria-hidden="true"
      draggable={false}
      loading={eager ? "eager" : "lazy"}
      decoding="async"
      onError={(event) => { event.currentTarget.style.visibility = "hidden"; }}
      className={`home-illustration ${className}`}
    />
  );
}
