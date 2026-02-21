"use client";

import CategoryModulePage from "@/components/CategoryModulePage";
import { getCategoryByRoute } from "@/lib/categoryCatalog";

export default function MonitoringPage() {
  const category = getCategoryByRoute("/monitoring");
  if (!category) return null;
  return <CategoryModulePage category={category} />;
}

