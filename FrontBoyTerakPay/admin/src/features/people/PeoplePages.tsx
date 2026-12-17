import { Link } from "react-router-dom";

import { Button, PageHeader } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import { UsersTable } from "@/features/people/UsersTable";

export function SellersPage() {
  const { can } = useAuth();
  return (
    <>
      <PageHeader
        title="Sotuvchilar"
        description="Savdo joyi ijarachilarini boshqarish"
        actions={
          can("user.create") ? (
            <Link to="/sellers/new">
              <Button>Sotuvchi qo'shish</Button>
            </Link>
          ) : null
        }
      />
      <UsersTable
        role="SELLER"
        detailBase="/sellers"
        emptyTitle="Sotuvchi topilmadi"
        createLink="/sellers/new"
        createLabel="Sotuvchi qo'shish"
      />
    </>
  );
}

export function AllUsersPage() {
  return (
    <>
      <PageHeader
        title="Foydalanuvchilar"
        description="Tizimdagi barcha hisoblar — rol, holat va Telegram bog'lanishi"
      />
      <UsersTable emptyTitle="Foydalanuvchi topilmadi" />
    </>
  );
}
