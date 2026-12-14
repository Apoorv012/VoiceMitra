import type { Metadata } from "next";
import { Newsreader } from "next/font/google";
import Link from "next/link";
import { CONTACT_EMAIL } from "@/components/landing/contact";
import { Mic } from "@/components/landing/Mic";
import s from "@/components/landing/landing.module.css";

// What VoiceMitra stores and who handles it. Keep it in step with the code: a new provider, a new kind of record
// or a changed lifetime belongs here too.

const serif = Newsreader({ subsets: ["latin"], variable: "--font-serif", display: "swap", axes: ["opsz"] });

export const metadata: Metadata = {
  title: "Privacy",
  description: "What VoiceMitra stores, which services handle it, and how to have it deleted.",
  alternates: { canonical: "/privacy" },
};

const SERVICES: { name: string; what: string }[] = [
  { name: "Sarvam AI", what: "Turns speech into text and text into speech during a call, and can write the agent's replies." },
  { name: "Google Gemini", what: "Can write the agent's replies instead of Sarvam, and reads prescription photos for clinic staff." },
  { name: "LiveKit", what: "Carries the live audio of a call." },
  { name: "MongoDB Atlas", what: "The database that holds the records listed above." },
  { name: "Firebase (Google)", what: "Makes Android phones ring and shows alerts. It gets ids only, never names or health details." },
  { name: "Vercel", what: "Hosts this website and counts page visits, without cookies." },
  { name: "Oracle Cloud", what: "Hosts the server that runs the calls." },
];

export default function Privacy() {
  return (
    <div className={`${s.page} ${serif.variable}`}>
      <header className={s.in}>
        <nav className={s.nav} aria-label="Main">
          <Link className={s.logo} href="/"><span className={s.logoMark}><Mic /></span><span translate="no">VoiceMitra</span></Link>
          <div className={s.acts}><Link className={`${s.b} ${s.ghost}`} href="/login">Log in</Link></div>
        </nav>
      </header>

      <main className={`${s.in} ${s.doc}`}>
        <h1>Privacy</h1>
        <p className={s.docLead}>
          VoiceMitra calls people about their medicines, so it handles health information. This page says what it keeps,
          who else handles it, and how to have it deleted.
        </p>
        <p className={s.docMeta}>Last updated 14 December 2026</p>

        <div className={s.docNote}>
          <strong>VoiceMitra is not an emergency service and doesn&apos;t give medical advice.</strong> It can miss a warning
          sign. In an emergency in India, call <a href="tel:112">112</a>.
        </div>

        <p lang="hi" className={s.docHindi}>
          संक्षेप में: VoiceMitra आपकी दवाइयाँ, कॉल की लिखित बातचीत और आपकी बताई तकलीफ़ें सहेजता है। कॉल की आवाज़ रिकॉर्ड नहीं होती।
          अपनी जानकारी हटवाने के लिए हमें ईमेल करें। आपात स्थिति में 112 पर कॉल करें।
        </p>

        <h2>What we keep</h2>
        <ul>
          <li><b>About the patient:</b> name, age, phone number, address if given, allergies, and any notes the clinic adds.</li>
          <li><b>Medicines:</b> what is taken, how much and when, and whether each dose was taken.</li>
          <li>
            <b>Calls:</b> a written transcript, the symptoms mentioned, and a score for how serious they sounded. VoiceMitra
            doesn&apos;t record the audio.
          </li>
          <li><b>Family contact:</b> name, relation, phone number, and the alerts sent to them.</li>
          <li><b>Sign-in:</b> a username, and a scrambled form of the password that we can&apos;t read back.</li>
          <li><b>Connected phones:</b> the phone&apos;s name and the address used to make it ring.</li>
          <li><b>Messages to us:</b> what you write in the contact form, an access request or feedback.</li>
        </ul>
        <p>
          A prescription photo is read once to fill in a form for staff to check. VoiceMitra doesn&apos;t store the photo.
        </p>

        <h2>Who can see it</h2>
        <ul>
          <li>The patient sees their own records.</li>
          <li>The family contact sees the patient&apos;s doses, their alerts and a short note on how the patient is doing.</li>
          <li>The staff who run VoiceMitra for the patient see everything above except passwords.</li>
        </ul>
        <p>We don&apos;t sell this information or use it for advertising.</p>

        <h2>Services that help run it</h2>
        <p>Each one handles only what its job needs, under its own terms.</p>
        <dl className={s.docList}>
          {SERVICES.map((x) => <div key={x.name}><dt>{x.name}</dt><dd>{x.what}</dd></div>)}
        </dl>

        <h2>The demo</h2>
        <p>
          The demo gives you your own copy of a made-up patient. Anything you say or type is handled like a real call, so
          please don&apos;t use real health details. The copy and its conversations are deleted from our database about two
          hours after you start, or as soon as you end the demo. Feedback you send is kept.
        </p>

        <h2>Cookies</h2>
        <p>
          One cookie keeps you signed in, and goes away when you sign out. Your browser also remembers your language. There are
          no advertising or tracking cookies.
        </p>

        <h2>See, correct or delete your data</h2>
        <p>
          We keep records until you ask us to delete them. Write to <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a> to
          get a copy, fix a mistake or have everything removed. We may first check that the request comes from the patient or
          their family.
        </p>
      </main>

      <footer className={s.footer}>
        <div className={s.in}>
          <span>© 2026 VoiceMitra</span>
          <div className={s.fl}><Link href="/">Home</Link><Link href="/#contact">Contact</Link></div>
        </div>
      </footer>
    </div>
  );
}
