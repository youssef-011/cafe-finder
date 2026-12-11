import { PersonalPage } from "../../features/account/account";
export const metadata = { title: "Your account", description: "View your Cafe Finder account and saved cafés.", robots: { index: false } };

export default function Page() { return <PersonalPage favorites={false} />; }
