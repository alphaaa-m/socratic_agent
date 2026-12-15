"use client";

import Image from "next/image";
import {
  AnimatePresence,
  motion,
  useReducedMotion,
} from "motion/react";
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";

type RevealProps = {
  children: ReactNode;
  className?: string;
  delay?: number;
};

export function Reveal({ children, className, delay = 0 }: RevealProps) {
  const reduceMotion = useReducedMotion();

  return (
    <motion.div
      className={className}
      initial={reduceMotion ? false : { opacity: 0, y: 18 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, amount: 0.16 }}
      transition={{
        duration: reduceMotion ? 0 : 0.55,
        delay: reduceMotion ? 0 : delay,
        ease: [0.16, 1, 0.3, 1],
      }}
    >
      {children}
    </motion.div>
  );
}

export function HeroConversationPreview() {
  const reduceMotion = useReducedMotion();
  const [step, setStep] = useState(1);

  useEffect(() => {
    if (reduceMotion) {
      setStep(6);
      return;
    }

    const timeline = [
      { step: 2, pause: 850 },
      { step: 3, pause: 760 },
      { step: 4, pause: 1050 },
      { step: 5, pause: 900 },
      { step: 6, pause: 740 },
    ];
    let elapsed = 0;
    const timers = timeline.map(({ step: nextStep, pause }) => {
      elapsed += pause;
      return window.setTimeout(() => setStep(nextStep), elapsed);
    });

    return () => timers.forEach((timer) => window.clearTimeout(timer));
  }, [reduceMotion]);

  return (
    <div className="conversation-wrap" role="group" aria-label="Sample Socratic learning conversation">
      <motion.div
        className="floating-owl-card"
        animate={reduceMotion ? { y: 0 } : { y: [0, -6, 0] }}
        transition={reduceMotion ? { duration: 0 } : { duration: 4.8, repeat: Infinity, ease: "easeInOut" }}
      >
        <Image src="/maiexis-favicon.jpeg" alt="" width={42} height={42} />
        <span><strong>Think it through.</strong><small>One question at a time</small></span>
      </motion.div>
      <div className="conversation-card">
        <div className="conversation-topline">
          <div className="conversation-brand">
            <Image src="/maiexis-favicon.jpeg" alt="" width={38} height={38} />
            <span><strong>Maiexis</strong><small>Your learning companion</small></span>
          </div>
          <span className="session-label"><span /> Learning session</span>
        </div>
        <div className="conversation-subject"><span>PHYSICS</span><span className="subject-divider" /> GRAVITY</div>
        <div className="conversation-messages" aria-live="polite" aria-relevant="additions text">
          <AnimatePresence initial={false}>
            {step >= 1 && (
              <motion.div
                className="chat-message chat-learner"
                key="learner-question"
                initial={reduceMotion ? false : { opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={reduceMotion ? undefined : { opacity: 0, y: -4 }}
                transition={{ duration: reduceMotion ? 0 : 0.34, ease: "easeOut" }}
              >
                <span className="chat-speaker">YOU</span>
                <p>Why do objects fall toward the Earth?</p>
              </motion.div>
            )}
            {step === 2 && (
              <motion.div
                className="typing-indicator"
                key="typing-first"
                role="status"
                aria-label="Maiexis is thinking"
                initial={reduceMotion ? false : { opacity: 0, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                exit={reduceMotion ? undefined : { opacity: 0, y: -3 }}
                transition={{ duration: reduceMotion ? 0 : 0.2 }}
              >
                <span /><span /><span />
              </motion.div>
            )}
            {step >= 3 && (
              <motion.div
                className="chat-message chat-guide"
                key="guide-question"
                initial={reduceMotion ? false : { opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={reduceMotion ? undefined : { opacity: 0, y: -4 }}
                transition={{ duration: reduceMotion ? 0 : 0.34, ease: "easeOut" }}
              >
                <span className="chat-speaker"><span className="chat-speaker-dot" /> MAIEXIS</span>
                <p>When you let go of something, what do you notice it does?</p>
              </motion.div>
            )}
            {step >= 4 && (
              <motion.div
                className="chat-message chat-learner chat-learner-followup"
                key="learner-answer"
                initial={reduceMotion ? false : { opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={reduceMotion ? undefined : { opacity: 0, y: -4 }}
                transition={{ duration: reduceMotion ? 0 : 0.34, ease: "easeOut" }}
              >
                <span className="chat-speaker">YOU</span>
                <p>It falls down to the ground.</p>
              </motion.div>
            )}
            {step === 5 && (
              <motion.div
                className="typing-indicator"
                key="typing-second"
                role="status"
                aria-label="Maiexis is thinking"
                initial={reduceMotion ? false : { opacity: 0, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                exit={reduceMotion ? undefined : { opacity: 0, y: -3 }}
                transition={{ duration: reduceMotion ? 0 : 0.2 }}
              >
                <span /><span /><span />
              </motion.div>
            )}
            {step >= 6 && (
              <motion.div
                className="chat-message chat-guide chat-guide-last"
                key="guide-followup"
                initial={reduceMotion ? false : { opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: reduceMotion ? 0 : 0.34, ease: "easeOut" }}
              >
                <span className="chat-speaker"><span className="chat-speaker-dot" /> MAIEXIS</span>
                <p>What might Earth have that draws it closer?</p>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
        <div className="conversation-footer"><span className="thinking-spark">✳</span> Your thinking is the way forward.</div>
      </div>
      <div className="conversation-caption"><span className="caption-line" /> A sample of learning by discovery</div>
    </div>
  );
}

const principles = [
  { label: "Start with curiosity", title: "Ask", description: "Open a door with a question that sparks curiosity.", mark: "?" },
  { label: "Make connections", title: "Think", description: "Connect ideas, test assumptions, and build your reasoning.", mark: "↗" },
  { label: "Build understanding", title: "Discover", description: "Arrive at conclusions you understand and can explain.", mark: "✳" },
];

export function PrinciplesJourney() {
  const reduceMotion = useReducedMotion();

  return (
    <div className="principles-row">
      {principles.map((principle, index) => (
        <motion.article
          className="principle-card"
          key={principle.title}
          initial={reduceMotion ? false : { opacity: 0, y: 12 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, amount: 0.25 }}
          transition={{ duration: reduceMotion ? 0 : 0.45, delay: reduceMotion ? 0 : index * 0.16 }}
          whileHover={reduceMotion ? undefined : { y: -3 }}
        >
          <div className="principle-card-top">
            <span className="principle-kicker">{principle.label}</span>
            <motion.span
              className="principle-mark"
              aria-hidden="true"
              whileHover={reduceMotion ? undefined : { rotate: 8, y: -2 }}
            >
              {principle.mark}
            </motion.span>
          </div>
          <h3>{principle.title}</h3>
          <p>{principle.description}</p>
        </motion.article>
      ))}
    </div>
  );
}

type Feature = {
  title: string;
  description: string;
  icon: string;
  index: number;
};

export function AnimatedFeatureCard({ title, description, icon, index }: Feature) {
  const reduceMotion = useReducedMotion();

  return (
    <motion.article
      className="feature-card"
      initial={reduceMotion ? false : { opacity: 0, y: 22 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, amount: 0.28 }}
      transition={{ duration: reduceMotion ? 0 : 0.55, delay: reduceMotion ? 0 : index * 0.11 }}
      whileHover={reduceMotion ? undefined : { y: -5, transition: { duration: 0.2 } }}
      whileTap={reduceMotion ? undefined : { scale: 0.99 }}
    >
      <div className="feature-card-top"><span className="feature-icon" aria-hidden="true">{icon}</span></div>
      <h3>{title}</h3>
      <p>{description}</p>
      <div className="feature-bottom-rule" />
    </motion.article>
  );
}
