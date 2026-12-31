// USD per million tokens. Standard short rates for OpenAI, global Standard for
// Bedrock, peak for DeepSeek. Keep prices fixed over the illustrative workload.
const switching = (() => {
  const models = {
    sol: {name:'GPT-6.2 Sol', input:2, cached:.10, output:10},
    glm: {name:'GLM 5.3', input:1.68, cached:.312, output:5.28},
    terra: {name:'GPT-6.1 Terra', input:1, cached:.05, output:5},
    flash: {name:'DeepSeek V4.1 Flash', input:.30, cached:.006, output:1.20}
  };
  const warm = .99;
  const limit = 1000;
  const task = {newInput:1500, output:500, reasoning:0};

  function request(work, price, index, firstKept) {
    const before = work.context + index * (work.newInput + work.output);
    const cached = before * (index === 0 ? firstKept : warm);
    return (cached * price.cached + (before - cached + work.newInput) * price.input
      + work.output * price.output + work.reasoning * (price.reasoning ?? price.output)) / 1e6;
  }

  // Same accumulation and first-crossing tolerance as code/switch_or_stay.py.
  // The horizon decision is separate since savings can reverse as text grows.
  function compare(work, stay, move, calls, kept) {
    const staying = [], moving = [];
    let balance = 0, first = null;
    for (let j = 0; j < Math.max(limit, calls); j++) {
      const a = request(work, stay, j, warm);
      const b = request(work, move, j, kept);
      balance += b - a;
      if (first === null && j < limit && balance <= 1e-12) first = j + 1;
      if (j < calls) {
        staying.push((staying[j-1] ?? 0) + a);
        moving.push((moving[j-1] ?? 0) + b);
      }
      if (first !== null && j+1 >= calls) break;
    }
    return {staying, moving, first};
  }
  return {models, task, warm, limit, request, compare};
})();
if (typeof module !== 'undefined') module.exports = switching;
