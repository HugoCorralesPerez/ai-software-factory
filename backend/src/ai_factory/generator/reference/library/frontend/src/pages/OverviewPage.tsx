import { useState } from "react";

import { useCollectionValue, useMonthlyAcquisitions } from "../api/reports";
import {
  BarChart,
  ErrorState,
  LoadingState,
  PageHeader,
  StatCard,
  TextField,
} from "../components/ui";
import { currentMonth, formatInteger, formatMoney, formatMonth } from "../lib/format";
import { errorMessage } from "../lib/http";

export function OverviewPage() {
  const [month, setMonth] = useState(currentMonth());
  const collection = useCollectionValue();
  const acquisitions = useMonthlyAcquisitions({ month });
  const failure = collection.error ?? acquisitions.error;

  return (
    <>
      <PageHeader
        title="Overview"
        description="See at a glance how large the collection is and what was bought in a month."
        actions={
          <TextField
            label="Month"
            type="month"
            value={month}
            onChange={(event) => setMonth(event.target.value || currentMonth())}
          />
        }
      />

      {failure && <ErrorState message={errorMessage(failure)} />}
      {!failure && (collection.isPending || acquisitions.isPending) && <LoadingState />}

      {collection.data && acquisitions.data && (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            <StatCard
              label="Books in the collection"
              value={formatInteger(collection.data.book_count)}
            />
            <StatCard label="Collection value" value={formatMoney(collection.data.total_value)} />
            <StatCard
              label="Spent this month"
              value={formatMoney(acquisitions.data.total_spent)}
              hint={formatMonth(month)}
            />
          </div>
          <BarChart
            title="Spending by author"
            data={acquisitions.data.by_author.map((item) => ({
              label: item.author,
              value: item.total_spent,
            }))}
            format={formatMoney}
          />
        </>
      )}
    </>
  );
}
