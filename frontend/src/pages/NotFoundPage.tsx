import { PageHeader } from "../components/shell/PageHeader";
import { ButtonLink } from "../components/ui";

export function NotFoundPage() {
  return (
    <>
      <PageHeader title="This page does not exist">
        The address may be wrong, or what it showed may have been deleted.
      </PageHeader>
      <ButtonLink to="/">Go to the dashboard</ButtonLink>
    </>
  );
}
