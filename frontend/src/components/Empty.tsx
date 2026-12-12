/** État vide sobre : texte seul, centré, sans grosse icône. */
export function Empty({ title, description, fill }: { title?: string; description?: string; fill?: boolean }) {
    return (
        <div className={`empty${fill ? " empty-fill" : ""}`}>
            {title && <div className="empty-title">{title}</div>}
            {description && <div className="empty-desc">{description}</div>}
        </div>
    );
}
