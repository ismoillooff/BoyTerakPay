import { Navigate, Route, Routes } from "react-router-dom";
import { CashierProvider, useCashier } from "./CashierContext";
import { CashierBottomNav } from "./components/CashierChrome";
import { CashboxEntryPage, CashboxPage, HandoverDetailPage, HandoversPage, HistoryPage, HomePage, NotificationsPage, ProfilePage } from "./pages";
import { EmptyState, FullScreenLoader, RetryState } from "@/shared/ui/states";

function Shell() { const { me, loading, error, reload } = useCashier(); if (loading && !me) return <FullScreenLoader label="Kassa yuklanmoqda…" />; if (error) return error.status === 403 ? <EmptyState title="Panel ochilmadi" description={error.message} icon="lock" /> : <RetryState description={error.message} requestId={error.requestId} code={error.code} status={error.status} onRetry={reload} />; if (!me?.markets.length) return <EmptyState title="Faol bozor yo'q" description="Kassirga bozor biriktirilmagan." icon="bank" />; return <><Routes><Route index element={<HomePage />} /><Route path="handovers" element={<HandoversPage />} /><Route path="handovers/:publicId" element={<HandoverDetailPage />} /><Route path="cashbox" element={<CashboxPage />} /><Route path="cashbox/:publicId" element={<CashboxEntryPage />} /><Route path="history" element={<HistoryPage />} /><Route path="profile" element={<ProfilePage />} /><Route path="notifications" element={<NotificationsPage />} /><Route path="*" element={<Navigate to="/cashier" replace />} /></Routes><CashierBottomNav /></>; }
export function CashierApp() { return <CashierProvider><Shell /></CashierProvider>; }
