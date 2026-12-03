import { Link } from "react-router-dom";
import { PageHeader } from "../components/ui";

export function NotFound() {
  return (
    <PageHeader title="Page not found" lead={<>That page does not exist. <Link to="/">Go to the overview</Link>.</>} />
  );
}
