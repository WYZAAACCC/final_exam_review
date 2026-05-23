import { useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeRaw from 'rehype-raw'

interface Props {
  content: string
}

export default function MarkdownViewer({ content }: Props) {
  const [fontSize, setFontSize] = useState(15)

  return (
    <div style={{ position: 'relative' }}>
      {/* Toolbar */}
      <div style={{
        display: 'flex',
        justifyContent: 'flex-end',
        alignItems: 'center',
        gap: '0.5rem',
        padding: '0.5rem 0.75rem',
        background: '#f8fafc',
        borderBottom: '1px solid #e5e7eb',
        borderRadius: '8px 8px 0 0',
        position: 'sticky',
        top: 0,
        zIndex: 10,
      }}>
        <span style={{ fontSize: '0.72rem', color: '#94a3b8' }}>
          字数: {content.length.toLocaleString()}
        </span>
        <div style={{ display: 'flex', gap: '0.25rem', alignItems: 'center' }}>
          <button
            onClick={() => setFontSize(s => Math.max(12, s - 1))}
            style={{
              width: 28, height: 28, border: '1px solid #d1d5db', borderRadius: 4,
              background: '#fff', cursor: 'pointer', fontSize: 14, lineHeight: '26px',
              textAlign: 'center', padding: 0,
            }}
          >A-</button>
          <button
            onClick={() => setFontSize(s => Math.min(20, s + 1))}
            style={{
              width: 28, height: 28, border: '1px solid #d1d5db', borderRadius: 4,
              background: '#fff', cursor: 'pointer', fontSize: 14, lineHeight: '26px',
              textAlign: 'center', padding: 0,
            }}
          >A+</button>
        </div>
      </div>

      {/* Content */}
      <div
        className="markdown-body"
        style={{
          padding: '1.5rem 2rem',
          fontSize: `${fontSize}px`,
          lineHeight: 1.9,
          color: '#1e293b',
          maxWidth: 900,
          margin: '0 auto',
        }}
      >
        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
          rehypePlugins={[rehypeRaw]}
          components={{
            // Tables
            table: ({ children, ...props }) => (
              <div style={{ overflowX: 'auto', margin: '1.25rem 0' }}>
                <table
                  style={{
                    width: '100%',
                    borderCollapse: 'collapse',
                    fontSize: '0.92em',
                    border: '1px solid #d1d5db',
                    borderRadius: 8,
                    overflow: 'hidden',
                  }}
                  {...props}
                >
                  {children}
                </table>
              </div>
            ),
            thead: ({ children }) => (
              <thead style={{ background: 'linear-gradient(135deg, #667eea, #764ba2)' }}>
                {children}
              </thead>
            ),
            th: ({ children }) => (
              <th style={{
                padding: '0.6rem 0.85rem',
                textAlign: 'left',
                fontWeight: 700,
                color: '#fff',
                border: 'none',
                fontSize: '0.9em',
              }}>
                {children}
              </th>
            ),
            td: ({ children }) => (
              <td style={{
                padding: '0.5rem 0.85rem',
                borderBottom: '1px solid #e5e7eb',
                borderRight: '1px solid #f1f5f9',
                background: '#fff',
              }}>
                {children}
              </td>
            ),
            tr: ({ children }) => (
              <tr style={{ borderBottom: '1px solid #e5e7eb' }}>
                {children}
              </tr>
            ),

            // Headings
            h1: ({ children }) => (
              <h1 style={{
                fontSize: '1.8em',
                fontWeight: 800,
                color: '#1e293b',
                borderBottom: '3px solid #4f46e5',
                paddingBottom: '0.5rem',
                marginTop: '1.5rem',
                marginBottom: '1rem',
              }}>
                {children}
              </h1>
            ),
            h2: ({ children }) => (
              <h2 style={{
                fontSize: '1.4em',
                fontWeight: 700,
                color: '#334155',
                borderLeft: '4px solid #4f46e5',
                paddingLeft: '0.75rem',
                marginTop: '1.5rem',
                marginBottom: '0.75rem',
              }}>
                {children}
              </h2>
            ),
            h3: ({ children }) => (
              <h3 style={{
                fontSize: '1.15em',
                fontWeight: 700,
                color: '#475569',
                marginTop: '1.25rem',
                marginBottom: '0.5rem',
              }}>
                {children}
              </h3>
            ),

            // Code blocks
            code: ({ className, children, ...props }: any) => {
              const isInline = !className
              if (isInline) {
                return (
                  <code style={{
                    background: '#f1f5f9',
                    color: '#be185d',
                    padding: '0.15em 0.4em',
                    borderRadius: 4,
                    fontSize: '0.9em',
                    fontFamily: "'Fira Code', 'Consolas', monospace",
                  }} {...props}>
                    {children}
                  </code>
                )
              }
              return (
                <pre style={{
                  background: '#1e293b',
                  color: '#e2e8f0',
                  padding: '1rem 1.25rem',
                  borderRadius: 8,
                  overflowX: 'auto',
                  fontSize: '0.85em',
                  lineHeight: 1.6,
                }}>
                  <code className={className} {...props}>{children}</code>
                </pre>
              )
            },

            // Lists
            ul: ({ children }) => (
              <ul style={{ paddingLeft: '1.5rem', margin: '0.75rem 0' }}>
                {children}
              </ul>
            ),
            ol: ({ children }) => (
              <ol style={{ paddingLeft: '1.5rem', margin: '0.75rem 0' }}>
                {children}
              </ol>
            ),
            li: ({ children }) => (
              <li style={{ marginBottom: '0.35rem' }}>
                {children}
              </li>
            ),

            // Blockquote
            blockquote: ({ children }) => (
              <blockquote style={{
                borderLeft: '4px solid #818cf8',
                paddingLeft: '1rem',
                margin: '1rem 0',
                color: '#475569',
                background: '#f8fafc',
                padding: '0.75rem 1rem',
                borderRadius: '0 6px 6px 0',
              }}>
                {children}
              </blockquote>
            ),

            // Links
            a: ({ href, children }) => (
              <a href={href} style={{ color: '#4f46e5', fontWeight: 600, textDecoration: 'underline' }}>
                {children}
              </a>
            ),

            // Horizontal rule
            hr: () => (
              <hr style={{
                border: 'none',
                height: 2,
                background: 'linear-gradient(90deg, #e5e7eb, #818cf8, #e5e7eb)',
                margin: '1.5rem 0',
              }} />
            ),

            // Paragraph
            p: ({ children }) => (
              <p style={{ margin: '0.6rem 0' }}>
                {children}
              </p>
            ),

            // Strong / Emphasis
            strong: ({ children }) => (
              <strong style={{ fontWeight: 700, color: '#1e293b' }}>
                {children}
              </strong>
            ),

            // Images
            img: ({ src, alt }) => {
              const imgSrc = src?.startsWith('http') ? src : `/api/v1/video/screenshots/${src}`
              return (
                <div style={{ margin: '1rem 0', textAlign: 'center' }}>
                  <img
                    src={imgSrc}
                    alt={alt || ''}
                    style={{
                      maxWidth: '100%',
                      borderRadius: 8,
                      boxShadow: '0 2px 12px rgba(0,0,0,0.1)',
                    }}
                  />
                  {alt && (
                    <p style={{ fontSize: '0.8rem', color: '#94a3b8', marginTop: '0.35rem' }}>
                      {alt}
                    </p>
                  )}
                </div>
              )
            },
          }}
        >
          {content}
        </ReactMarkdown>
      </div>
    </div>
  )
}
