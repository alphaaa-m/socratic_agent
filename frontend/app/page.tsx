import { cookies } from "next/headers";
import { REFRESH_COOKIE } from "@/lib/auth-cookies";
import Image from "next/image";
import Link from "next/link";
import {
  AnimatedFeatureCard,
  HeroConversationPreview,
  PrinciplesJourney,
  Reveal,
} from "@/components/landing/motion-effects";

const steps = [
  {
    label: "Start with curiosity",
    title: "Bring your question",
    description: "Start with a topic, a tricky problem, or something you have always wondered about.",
  },
  {
    label: "Share your thinking",
    title: "Share what you think",
    description: "Put your current understanding into words. Every good insight has a starting point.",
  },
  {
    label: "Explore the idea",
    title: "Follow the questions",
    description: "Work through thoughtful prompts that help you test an idea and spot what is missing.",
  },
  {
    label: "Make it your own",
    title: "Make it your own",
    description: "Connect the pieces and arrive at understanding you can explain for yourself.",
  },
];

const features = [
  {
    title: "Guided conversations",
    description: "Explore a subject through tutoring conversations that keep your thinking at the center.",
    icon: "↗",
  },
  {
    title: "A nudge when you need it",
    description: "Ask for a hint when you feel stuck, then keep working through the problem yourself.",
    icon: "✳",
  },
  {
    title: "Progress you can see",
    description: "Review your learning sessions and track how your understanding grows over time.",
    icon: "⌁",
  },
];

export default async function HomePage() {
  const signedIn = (await cookies()).has(REFRESH_COOKIE);
  const destination = signedIn ? "/dashboard" : "/register";
  return (
    <main className="landing-page" id="top">
      <header className="landing-header">
        <div className="landing-header-inner">
          <Link className="landing-brand" href="#top" aria-label="Maiexis AI home">
            <Image
              className="landing-brand-icon"
              src="/maiexis-favicon.jpeg"
              alt=""
              width={48}
              height={48}
              priority
            />
            <span>Maiexis AI</span>
          </Link>
          <nav className="landing-nav" aria-label="Main navigation">
            <Link href="#top">Home</Link>
            <Link href="#how-it-works">How it works</Link>
            <Link href="#features">Features</Link>
            <Link href="#about">About</Link>
          </nav>
          <div className="landing-header-actions">
            {!signedIn && <Link className="landing-login" href="/login">Log in</Link>}
            <Link className="landing-button landing-button-small" href={destination}>
              {signedIn ? "Dashboard" : "Start learning"} <span aria-hidden="true">↗</span>
            </Link>
          </div>
        </div>
      </header>

      <section className="landing-hero" aria-labelledby="hero-title">
        <div className="landing-hero-inner">
          <div className="landing-hero-copy">
            <p className="landing-eyebrow"><span className="eyebrow-dot" /> A new way to learn</p>
            <h1 id="hero-title" className="hero-headline">
              <span className="hero-headline-line hero-headline-first">Maiexis doesn’t think for you.</span>
              <em className="hero-headline-line hero-headline-second">It helps you think better.</em>
            </h1>
            <Reveal className="hero-support" delay={0.24}>
              <p className="landing-hero-description">
                Your Socratic AI learning companion asks thoughtful questions, challenges assumptions, and helps you discover understanding that lasts.
              </p>
              <div className="landing-hero-actions">
                <Link className="landing-button" href={destination}>{signedIn ? "Continue learning" : "Start exploring"} <span aria-hidden="true">↗</span></Link>
                <Link className="landing-text-link" href="#how-it-works">Discover how it works <span aria-hidden="true">↓</span></Link>
              </div>
              <div className="landing-hero-note">
                <span className="landing-note-mark" aria-hidden="true">✳</span>
                <span><strong>Ask. Think. Discover.</strong><br />A little more confidence with every question.</span>
              </div>
            </Reveal>
          </div>
          <HeroConversationPreview />
        </div>
        <div className="hero-bottom-line" aria-hidden="true"><span>CURIOSITY, MEET CLARITY</span></div>
      </section>

      <section className="landing-philosophy" id="about" aria-labelledby="philosophy-title">
        <Reveal className="landing-section-inner philosophy-grid">
          <div className="philosophy-copy">
            <p className="landing-eyebrow landing-eyebrow-dark">The idea behind Maiexis</p>
            <h2 id="philosophy-title">Great learning begins with a <em>great question.</em></h2>
            <p>Real understanding comes from more than finding the right answer. It grows when you question, reason, make connections, and put ideas into your own words.</p>
            <p>Inspired by the Socratic method, Maiexis makes learning an active conversation—one where curiosity leads and you do the discovering.</p>
            <Link className="landing-text-link philosophy-link" href="#how-it-works">See the learning journey <span aria-hidden="true">→</span></Link>
          </div>
          <div className="logo-story-card">
            <div className="logo-story-top"><span className="logo-story-label">A name with a purpose</span><span className="logo-story-star">✳</span></div>
            <Image
              className="logo-story-image"
              src="/maiexis-logo.png"
              alt="Maiexis — Ask, Think, Discover. A Socratic AI Learning Companion."
              width={1536}
              height={1024}
              sizes="(max-width: 760px) 80vw, 420px"
            />
            <p><strong>Maieutic</strong> is learning through questions. <strong>Praxis</strong> is learning through doing. Maiexis brings both together.</p>
          </div>
        </Reveal>
        <PrinciplesJourney />
      </section>

      <section className="landing-process" id="how-it-works" aria-labelledby="process-title">
        <div className="landing-section-inner">
          <Reveal className="section-heading-row">
            <div>
              <p className="landing-eyebrow landing-eyebrow-dark">A conversation with purpose</p>
              <h2 id="process-title">Learning is a conversation, <em>not a lecture.</em></h2>
            </div>
            <p className="section-intro">Bring what you are curious about. Maiexis helps you work through it, one good question at a time.</p>
          </Reveal>
          <div className="steps-grid">
            {steps.map((step, index) => (
              <Reveal className="step-card-reveal" delay={index * 0.1} key={step.title}>
                <article className="step-card">
                  <span className="step-label">{step.label}</span>
                  <div className="step-rule" />
                  <h3>{step.title}</h3>
                  <p>{step.description}</p>
                </article>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      <section className="landing-features" id="features" aria-labelledby="features-title">
        <div className="landing-section-inner">
          <Reveal className="features-heading">
            <p className="landing-eyebrow">Built for independent thinkers</p>
            <h2 id="features-title">Designed to develop <em>thinkers.</em></h2>
            <p>Practical tools for the part of learning that matters most: making ideas your own.</p>
          </Reveal>
          <div className="features-grid">
            {features.map((feature, index) => (
              <AnimatedFeatureCard {...feature} index={index} key={feature.title} />
            ))}
          </div>
        </div>
      </section>

      <section className="landing-audience" aria-labelledby="audience-title">
        <Reveal className="landing-section-inner audience-inner">
          <div><p className="landing-eyebrow landing-eyebrow-dark">For curious minds</p><h2 id="audience-title">For those who want to <em>understand.</em></h2></div>
          <p>Whether you are studying for class, exploring a new idea, or teaching through inquiry, Maiexis helps make room for better questions and deeper understanding.</p>
          <div className="audience-tags"><span>Students</span><span>Independent learners</span><span>Curious minds</span><span>Educators</span></div>
        </Reveal>
      </section>

      <section className="landing-cta" aria-labelledby="cta-title">
        <Reveal className="landing-cta-inner">
          <div className="cta-mark" aria-hidden="true"><Image src="/maiexis-favicon.jpeg" alt="" width={88} height={88} /></div>
          <p className="landing-eyebrow">Your next idea starts here</p>
          <h2 id="cta-title">The next great idea <em>starts with a question.</em></h2>
          <p>Stop collecting answers. Start building the ability to discover them.</p>
          <Link className="landing-button landing-button-light" href={destination}>{signedIn ? "Back to dashboard" : "Start your learning journey"} <span aria-hidden="true">↗</span></Link>
        </Reveal>
        <div className="cta-decoration cta-decoration-one" aria-hidden="true" />
        <div className="cta-decoration cta-decoration-two" aria-hidden="true" />
      </section>

      <footer className="landing-footer">
        <div className="landing-footer-inner">
          <Link className="landing-brand footer-brand" href="#top" aria-label="Maiexis AI home">
            <Image className="landing-brand-icon" src="/maiexis-favicon.jpeg" alt="" width={48} height={48} />
            <span>Maiexis AI</span>
          </Link>
          <div className="footer-tagline"><strong>Ask. Think. Discover.</strong><span>A Socratic AI learning companion.</span></div>
          <nav className="footer-links" aria-label="Footer navigation">
            <Link href="#top">Home</Link><Link href="#how-it-works">How it works</Link><Link href="#features">Features</Link><Link href="#about">About</Link>
          </nav>
          <p className="footer-copyright">© 2026 Maiexis AI. Built to inspire curiosity and independent thinking.</p>
        </div>
      </footer>
    </main>
  );
}
