import { memo } from 'react';
import Markdown from 'react-markdown';

const Link = ({ href, children }) => (
  <a href={href} target="_blank" rel="noreferrer">{children}</a>
);

const COMPONENTS = {
  a: Link,
  // A link instead of the image: answers can quote uploaded documents, and
  // loading an image from one would tell its author that it was read.
  img: ({ src, alt }) => <Link href={src}>{alt || src}</Link>,
};

// Raw HTML in the answer is shown as text: react-markdown does not render it.
function AnswerText({ text }) {
  return (
    <div className="answer-text text-sm break-words">
      <Markdown components={COMPONENTS}>{text}</Markdown>
    </div>
  );
}

export default memo(AnswerText);
