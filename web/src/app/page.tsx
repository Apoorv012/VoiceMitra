import type { Metadata } from "next";
import { JetBrains_Mono, Newsreader } from "next/font/google";
import Link from "next/link";
import { ContactForm, CopyEmail } from "@/components/landing/ContactForm";
import { Mic } from "@/components/landing/Mic";
import { RequestAccess } from "@/components/landing/RequestAccess";
import { TryDemo } from "@/components/landing/TryDemo";
import s from "@/components/landing/landing.module.css";

// The public homepage. Signing in is at /login (and the installed app opens there). The hero's main action is
// the demo: a made-up patient of the visitor's own, no sign-up. There are no self sign-ups for real accounts:
// people leave an email (#access) or write through the contact form (#contact).

const serif = Newsreader({ subsets: ["latin"], variable: "--font-serif", display: "swap", axes: ["opsz"] });
const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-mono", display: "swap", weight: ["400", "500"] });

const TITLE = "VoiceMitra · A daily call that keeps medicine on time";
const DESCRIPTION =
  "VoiceMitra phones patients at dose time in Hindi or English, logs each dose and symptom, and alerts the family when something is wrong.";

export const metadata: Metadata = {
  title: { absolute: TITLE },
  description: DESCRIPTION,
  alternates: { canonical: "/" },
  // What a shared link shows (WhatsApp, LinkedIn, X). The picture is app/opengraph-image.png, captured from a
  // one-off HTML layout of the hero + live-call console (1200x630); X falls back to it as well.
  openGraph: { type: "website", url: "/", siteName: "VoiceMitra", title: TITLE, description: DESCRIPTION },
  twitter: { card: "summary_large_image", title: TITLE, description: DESCRIPTION },
};

const WAVE = [8, 16, 12, 20, 10];

export default function Home() {
  return (
    <div className={`${s.page} ${serif.variable} ${mono.variable}`}>
      <header className={s.in}>
        <nav className={s.nav} aria-label="Main">
          <Link className={s.logo} href="/"><span className={s.logoMark}><Mic /></span><span translate="no">VoiceMitra</span></Link>
          <div className={s.links}>
            <a href="#how">How it works</a>
            <a href="#who">For hospitals</a>
            <a href="#who">For families</a>
            <a href="#contact">Contact</a>
          </div>
          <div className={s.acts}>
            <Link className={`${s.b} ${s.ghost}`} href="/login">Log in</Link>
            <a className={`${s.b} ${s.dark}`} href="#access">Request access</a>
          </div>
        </nav>
      </header>

      <main className={s.main}>
        <section className={`${s.in} ${s.hero}`}>
          <div className={s.orb} aria-hidden="true" />
          <span className={s.pill}>Hindi · English · Hinglish</span>
          <h1 className={s.h1}>A daily call that keeps <b>medicine on time</b></h1>
          <p className={s.sub}>
            VoiceMitra phones patients at dose time, asks if they took their medicine and how they feel, and alerts the
            family when something is wrong.
          </p>
          <p className={s.hindi} lang="hi">दवाई का समय, बस एक फ़ोन कॉल में।</p>
          <div className={s.ctas}>
            <TryDemo />
            <a className={`${s.b} ${s.lg} ${s.ghost}`} href="#call">
              <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M7 4.5v15l13-7.5z" /></svg>
              See a sample call
            </a>
          </div>
          <p className={s.ctaNote}>Talk to it in your browser as a made-up patient. No sign-up, and deleted after two hours.</p>
        </section>

        <section className={`${s.in} ${s.show}`} id="call" aria-label="Example call">
          <div className={s.console}>
            <div className={s.ctop}>
              <span className={s.live}>LIVE · 00:41</span>
              <span>Kamla Devi · PCM 500 · 9:00 am</span>
              <span className={s.wave} aria-hidden="true">
                {WAVE.map((h, i) => <i key={i} style={{ height: h, animationDelay: `${i * 0.15}s` }} />)}
              </span>
            </div>
            <div className={s.cbody}>
              <div className={s.tx}>
                <p className={`${s.bubble} ${s.agent}`}><small>VoiceMitra</small>Namaste Kamla ji. Aapki dawai ka time ho gaya hai. PCM 500 leni hai, kya aapne le li?</p>
                <p className={`${s.bubble} ${s.pt}`}><small>Kamla ji</small>Haan, le li. Par seene mein thoda dard ho raha hai.</p>
                <p className={`${s.bubble} ${s.agent}`}><small>VoiceMitra</small>Maine yeh note kar liya hai aur Anita ji ko bata diya hai. Agar takleef badh rahi hai to abhi 112 par call kijiye. Namaste.</p>
                <span className={s.flag}>⚠ Red flag: chest pain → family alerted</span>
              </div>
              <div className={s.side}>
                <div><h3>Dose</h3><div className={s.kv}><span>PCM 500</span><b className={s.ok}>Taken</b></div></div>
                <div><h3>Symptoms</h3><div className={s.kv}><span>Chest pain</span><b className={s.wr}>Today</b></div></div>
                <div>
                  <h3>What happens next</h3>
                  <div className={s.kv}><span>Step</span><b className={s.mono}>caregiver_alerted</b></div>
                  <div className={s.kv}><span>Action</span><b className={s.mono}>alert_caregiver</b></div>
                  <div className={s.kv}><span>Anita, daughter</span><b>Alerted</b></div>
                </div>
              </div>
            </div>
          </div>
          <p className={s.caption}>
            What the care team sees from a call: the conversation, the dose and symptoms it logged, and the moment it
            alerted the family.
          </p>
        </section>

        <section className={s.how} id="how">
          <div className={`${s.in} ${s.sec}`}>
            <div className={s.eyebrow}>How it works</div>
            <h2 className={s.secH} style={{ marginTop: 10 }}>One phone call, three jobs.</h2>
            <div className={s.steps}>
              <div className={s.step}><em>Step 1</em><h3>It calls at dose time</h3><p>The patient&apos;s phone rings like a normal call, at the times the doctor set. They answer it like any other call.</p></div>
              <div className={s.step}><em>Step 2</em><h3>It listens and logs</h3><p>Taken, skipped or forgotten, plus any symptoms with how bad and how long, saved as a clear record.</p></div>
              <div className={s.step}><em>Step 3</em><h3>It gets help</h3><p>For a warning sign such as chest pain, the family is alerted at once and the patient is told to call 112 if it gets worse. If nobody answers, the family hears about that too.</p></div>
            </div>
            <div className={s.never}>
              <span><b>It never</b> changes a dose.</span>
              <span><b>It never</b> gives a diagnosis.</span>
              <span><b>It always</b> raises an alert for a warning sign it recognises.</span>
            </div>
          </div>
        </section>

        <section className={`${s.in} ${s.sec} ${s.anchor}`} id="who">
          <h2 className={s.secH}>Made for the three people around every prescription.</h2>
          <div className={s.aud}>
            <div><div className={s.eyebrow}>Patients</div><h3>Just answer the phone</h3><p>Hindi or English, at the times the doctor set. Answer it like any other call.</p><Link href="/login">Patient sign in</Link></div>
            <div><div className={s.eyebrow}>Families</div><h3>Know they&apos;re okay</h3><p>Get an alert if they feel unwell or can&apos;t be reached, and see every dose on your own page.</p><Link href="/login">Family sign in</Link></div>
            <div><div className={s.eyebrow}>Hospitals</div><h3>See adherence at a glance</h3><p>Every call logged, and whoever needs attention shown first. For hospitals, an on-call doctor can join the same call. Available on request.</p><Link href="/login">Staff sign in</Link></div>
          </div>

          <div className={s.contact} id="contact">
            <div className={s.contactIntro}>
              <h2>Use it for your clinic or your family</h2>
              <p>
                We set up every account ourselves, so the medicines and phone numbers are right from the first call. Tell
                us who it&apos;s for, or just leave your email.
              </p>
              <RequestAccess />
              <CopyEmail />
              <div className={s.next}>
                <h3 className={s.nextTitle}>What happens next</h3>
                <ol>
                  <li><span className={s.nextNum}>1</span><span><b>We reply by email</b>Every message is read by a person, not a bot.</span></li>
                  <li><span className={s.nextNum}>2</span><span><b>A short demo call</b>We show a live reminder call, in Hindi or English.</span></li>
                  <li><span className={s.nextNum}>3</span><span><b>Set it up</b>If it fits, we add your patients, or your parent, and the calls start.</span></li>
                </ol>
              </div>
            </div>
            <ContactForm />
          </div>
        </section>
      </main>

      <footer className={s.footer}>
        <div className={s.in}>
          <span>© 2026 VoiceMitra · Not an emergency service. In an emergency in India, call 112.</span>
          <div className={s.fl}>
            <a href="#how">How it works</a>
            <Link href="/login">Log in</Link>
            <a href="#contact">Contact</a>
            <Link href="/privacy">Privacy</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
