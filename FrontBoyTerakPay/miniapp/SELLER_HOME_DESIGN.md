# Seller Home design foundation

Seller Home is a compact, mobile-first seller dashboard. It uses a white surface, dark navy type, Boyterak green as the financial action color, and restrained coral/blue semantic accents. Financial values are rendered from the seller dashboard and existing payment/cash APIs; the frontend does not calculate or invent them.

## Hierarchy

Header → greeting → active shop → today's payment hero → financial summary → smart reminder → quick actions → shop card → three recent payment rows → seller navigation.

## Tokens

The scoped tokens live in `src/features/seller/home/tokens.css`: green `#087A5B`, blue `#2563EB`, coral `#EF4444`, neutral background `#F7F8FA`, 10/12/16/20px radii, 8/12/16/22px spacing, and a restrained green hero shadow.

The default typeface remains the native system stack for fast Telegram Mini App loading. Money uses the existing integer-safe `formatUzs` formatter and tabular numerals.

## Components and behavior

`SellerHomePage` composes `ShopContext`, `TodayHero`, `FinancialSummary`, `Reminder`, `QuickActions`, `ShopCard`, and `RecentPayments`. Payment and cash sheets reuse existing production flows. Pending payment and pending cash are read from the existing seller endpoints and never presented as paid. The header badge is driven by SellerContext unread state.

## Illustrations and motion

Only isolated transparent WebP illustrations are used: payment success/due, reminder calendar, and market stall under `src/assets/seller/home/`. They contain no UI copy or financial values. They are decorative and have reserved dimensions; CSS provides a subtle float and respects reduced motion.

## Responsive behavior

The four quick actions remain a compact four-column row down to 320px with clipped labels avoided through ellipsis. Long seller/shop names truncate in context rows, the hero illustration is reduced and moved outward below 350px, and the content reserves space for the floating bottom navigation and safe-area insets.
