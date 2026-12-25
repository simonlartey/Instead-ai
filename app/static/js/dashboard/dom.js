// Small helpers that make elements and icons.

export const hydrateDashboardIcons = () => {
  if (window.lucide) {
    window.lucide.createIcons();
  }
};

export const createSavedIcon = (iconName) => {
  const icon = document.createElement("span");

  icon.setAttribute("aria-hidden", "true");
  icon.setAttribute("data-lucide", iconName);

  return icon;
};

export const createSavedElement = (tagName, className, text = "") => {
  const element = document.createElement(tagName);

  element.className = className;
  element.textContent = text;

  return element;
};
