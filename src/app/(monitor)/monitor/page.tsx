"use client";
import Link from "next/link";
import { BookRackPage } from "@chartui/index";

export default function Monitor() {
  return (
    <main className="container py-3">
      <p className="small mb-2"><Link href="/monitor/dock">Moving picture of the door dock</Link> · <Link href="/">Site</Link></p>
      <BookRackPage />
    </main>
  );
}
