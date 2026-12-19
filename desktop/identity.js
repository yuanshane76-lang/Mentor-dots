// The same pair of eyes at five different desks.
function face(k,n=44){
 const black="#191a1c";
 const bodies=[
 `<path fill="#ffb52e" d="M8 72Q1 49 17 31C29 17 41 11 60 15C79 18 88 35 93 60Q98 85 75 88L29 90Q13 90 8 72Z"/><path fill="#ed8b1a" d="M6 62Q14 78 36 79L79 78Q87 77 93 71Q93 87 74 89L30 90Q9 92 6 62"/><path d="M34 20Q35 4 57 4L47 15Q58 6 73 11L60 20Q45 15 34 20Z" fill="#27231e"/>`,
 `<path d="M6 74V40C6 22 20 12 34 12C43 12 50 16 54 22C58 17 64 14 70 14C84 14 91 26 91 39V73C91 84 84 89 74 89H24C12 89 6 84 6 74Z" fill="#568afb"/><path d="M6 39Q10 14 30 13C15 23 20 39 20 59V72C20 82 28 85 38 89H23Q6 89 6 74Z" fill="#3364d9"/><path d="M14 35Q15 22 29 19" fill="none" stroke="#8cb2ff" stroke-width="4" stroke-linecap="round"/><g transform="rotate(29 88 30)"><rect x="83" y="4" width="10" height="42" rx="2" fill="#ffc447"/><path d="M83 39H93L88 53Z" fill="#ffe0b3"/><path d="M86 48H90L88 54Z" fill="#262322"/><rect x="83" y="4" width="10" height="9" rx="2" fill="#fa7750"/><path d="M83 13h10v5H83Z" fill="#333"/></g>`,
 `<path d="M33 17Q46 6 61 17L89 41Q96 47 93 61L85 78Q82 88 65 88H29Q14 88 11 74L6 52Q4 44 14 35Z" fill="#54c58d"/><path d="M9 42Q12 77 36 80L84 80Q80 89 63 89H28Q14 88 10 73Z" fill="#289e6e"/><path d="M20 32Q24 11 47 10Q67 9 77 29L93 33Q96 38 83 38H20Z" fill="#173d39"/><path d="M34 32Q34 19 45 13M49 13Q59 18 60 30" fill="none" stroke="#336355" stroke-width="3"/><path d="M14 33Q43 29 92 32Q104 36 86 39H15Z" fill="#296551"/>`,
 `<path d="M31 85Q11 88 11 67Q-2 51 15 39Q10 19 31 20Q42 2 57 16Q78 7 80 29Q97 33 88 50Q104 69 82 76Q79 97 60 87Q44 98 31 85Z" fill="#f388a4"/><path d="M10 53C6 -7 94 -8 90 53" stroke="#252129" stroke-width="7" fill="none"/><rect x="3.5" y="43" width="14" height="27" rx="6" fill="#26232e"/><rect x="82" y="43" width="14" height="27" rx="6" fill="#26232e"/><path d="M90 68Q88 84 65 81" fill="none" stroke="#28252c" stroke-width="4" stroke-linecap="round"/><rect x="57" y="77" width="14" height="8" rx="4" fill="#27242a"/>`,
 `<path fill="#9880dd" d="M10 48L17 27Q18 20 32 20H68Q80 20 82 30L91 55V78Q91 89 78 89H22Q9 89 9 76Z"/><rect x="9" y="35" width="82" height="50" rx="14" fill="#b49af7"/><path d="M12 39Q0 34 13 20Q26 9 51 8L52 4Q53 1 58 3L57 9Q83 10 84 27L77 33Q50 23 12 39Z" fill="#30283d"/><path d="M13 35Q43 22 77 30L78 37Q49 31 14 44Z" fill="#514165"/>`
 ];
 const [x,y]=[[54,54],[56,51],[55,57],[51,51],[50,59]][k];
 const eyes=`<g transform="translate(${x} ${y})"><g class="eyes">
 <ellipse cx="-14" cy="0" rx="12" ry="16" fill="white"/><ellipse cx="13" cy="0" rx="12" ry="16" fill="white"/>
 <g class="pupils" fill="${black}"><ellipse cx="-11" cy="1" rx="6.8" ry="10"/><ellipse cx="16" cy="1" rx="6.8" ry="10"/></g></g>
 ${k===0?`<g fill="none" stroke="${black}" stroke-width="4.7"><circle cx="-17" cy="0" r="16.5"/><circle cx="17" cy="0" r="16.5"/><path d="M-33 -3 -45 -7M-3 -2Q0 -6 3 -2"/></g>`:''}
 ${k===4?'<path fill="#312a40" d="M-28 -16 -4 -11 -6 -16 -24 -22ZM4 -11 28 -16 26 -21 6 -16Z"/>':''}</g>`;
 return `<svg xmlns="http://www.w3.org/2000/svg" aria-hidden="true" class="face" viewBox="0 0 100 100" style="--s:${n}px;--delay:-${k*1.17}s">${bodies[k]}${eyes}</svg>`
}
const portrait=`<svg viewBox="0 0 40 40" class="pic"><rect width="40" height="40" fill="#ddd9cb"/><circle cx="26" cy="13" r="6.5" fill="#fffbe9"/><path fill="#89948f" d="M0 27 16 9 34 32H0Z"/><path fill="#465853" d="M0 27 10 22 16 26 26 17 40 24V40H0Z"/><path fill="#253532" d="M0 34 15 31 40 25V40H0Z"/></svg>`
