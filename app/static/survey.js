// Конструктор опроса: текстовому вопросу варианты не нужны — прячем поле.
document.addEventListener('DOMContentLoaded', function () {
  var kind = document.getElementById('question-kind');
  var optionsField = document.getElementById('options-field');
  if (!kind || !optionsField) { return; }

  function sync() {
    var isText = kind.value === 'text';
    optionsField.hidden = isText;
    var textarea = optionsField.querySelector('textarea');
    if (textarea) {
      textarea.disabled = isText;
      if (isText) { textarea.value = ''; }
    }
  }

  kind.addEventListener('change', sync);
  sync();
});
