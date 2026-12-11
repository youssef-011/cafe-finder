import { PersonalPage } from "../../features/account/account";
export const metadata = { title: "Your favorites", description: "Your personal list of saved cafés.", robots: { index: false } };

export default function Page() { return <PersonalPage favorites={true} />; }
