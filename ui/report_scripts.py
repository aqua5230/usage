"""JS template for the HTML usage report."""

HTML_TO_IMAGE_UMD = (
    "/* html-to-image v1.11.13 | MIT License | vendored from a local file. */\n"
    '!function(t,e){"object"==typeof exports&&"undefined"!=typeof module?e(exports):"function"==typeof define&&define.amd?define(["exports"],e):e((t="undefined"!=typeof globalThis?globalThis:t||self).htmlToImage={})}(this,(function(t){"use strict";function e(t,e,n,r){return new(n||(n=Promise))((function(i,o){function u(t){try{a(r.next(t))}catch(t){o(t)}}function c(t){try{a(r.throw(t))}catch(t){o(t)}}function a(t){var e;t.done?i(t.value):(e=t.value,e instanceof n?e:new n((function(t){t(e)}))).then(u,c)}a((r=r.apply(t,e||[])).next())}))}function n(t,e){var n,r,i,o,u={label:0,sent:function(){if(1&i[0])throw i[1];return i[1]},trys:[],ops:[]};return o={next:c(0),throw:c(1),return:c(2)},"function"==typeof Symbol&&(o[Symbol.iterator]=function(){return this}),o;function c(c){return function(a){return function(c){if(n)throw new TypeError("Generator is already executing.");for(;o&&(o=0,c[0]&&(u=0)),u;)try{if(n=1,r&&(i=2&c[0]?r.return:c[0]?r.throw||((i=r.return)&&i.call(r),0):r.next)&&!(i=i.call(r,c[1])).done)return i;switch(r=0,i&&(c=[2&c[0],i.value]),c[0]){case 0:case 1:i=c;break;case 4:return u.label++,{value:c[1],done:!1};case 5:u.label++,r=c[1],c=[0];continue;case 7:c=u.ops.pop(),u.trys.pop();continue;default:if(!(i=u.trys,(i=i.length>0&&i[i.length-1])||6!==c[0]&&2!==c[0])){u=0;continue}if(3===c[0]&&(!i||c[1]>i[0]&&c[1]<i[3])){u.label=c[1];break}if(6===c[0]&&u.label<i[1]){u.label=i[1],i=c;break}if(i&&u.label<i[2]){u.label=i[2],u.ops.push(c);break}i[2]&&u.ops.pop(),u.trys.pop();continue}c=e.call(t,u)}catch(t){c=[6,t],r=0}finally{n=i=0}if(5&c[0])throw c[1];return{value:c[0]?c[1]:void 0,done:!0}}([c,a])}}}var r,i=(r=0,function(){return r+=1,"u".concat("0000".concat((Math.random()*Math.pow(36,4)<<0).toString(36)).slice(-4)).concat(r)});function o(t){for(var e=[],n=0,r=t.length;n<r;n++)e.push(t[n]);return e}var u=null;function c(t){return void 0===t&&(t={}),u||(u=t.includeStyleProperties?t.includeStyleProperties:o(window.getComputedStyle(document.documentElement)))}function a(t,e){var n=(t.ownerDocument.defaultView||window).getComputedStyle(t).getPropertyValue(e);return n?parseFloat(n.replace("px","")):0}function s(t,e){void 0===e&&(e={});var n,r,i,o=e.width||(r=a(n=t,"border-left-width"),i=a(n,"border-right-width"),n.clientWidth+r+i),u=e.height||function(t){var e=a(t,"border-top-width"),n=a(t,"border-bottom-width");return t.clientHeight+e+n}(t);return{width:o,height:u}}var l=16384;function f(t,e){return void 0===e&&(e={}),t.toBlob?new Promise((function(n){t.toBlob(n,e.type?e.type:"image/png",e.quality?e.quality:1)})):new Promise((function(n){for(var r=window.atob(t.toDataURL(e.type?e.type:void 0,e.quality?e.quality:void 0).split(",")[1]),i=r.length,o=new Uint8Array(i),u=0;u<i;u+=1)o[u]=r.charCodeAt(u);n(new Blob([o],{type:e.type?e.type:"image/png"}))}))}function h(t){return new Promise((function(e,n){var r=new Image;r.onload=function(){r.decode().then((function(){requestAnimationFrame((function(){return e(r)}))}))},r.onerror=n,r.crossOrigin="anonymous",r.decoding="async",r.src=t}))}function d(t){return e(this,void 0,void 0,(function(){return n(this,(function(e){return[2,Promise.resolve().then((function(){return(new XMLSerializer).serializeToString(t)})).then(encodeURIComponent).then((function(t){return"data:image/svg+xml;charset=utf-8,".concat(t)}))]}))}))}function v(t,r,i){return e(this,void 0,void 0,(function(){var e,o,u;return n(this,(function(n){return e="http://www.w3.org/2000/svg",o=document.createElementNS(e,"svg"),u=document.createElementNS(e,"foreignObject"),o.setAttribute("width","".concat(r)),o.setAttribute("height","".concat(i)),o.setAttribute("viewBox","0 0 ".concat(r," ").concat(i)),u.setAttribute("width","100%"),u.setAttribute("height","100%"),u.setAttribute("x","0"),u.setAttribute("y","0"),u.setAttribute("externalResourcesRequired","true"),o.appendChild(u),u.appendChild(t),[2,d(o)]}))}))}var p=function(t,e){if(t instanceof e)return!0;var n=Object.getPrototypeOf(t);return null!==n&&(n.constructor.name===e.name||p(n,e))};function g(t,e,n,r){var i=".".concat(t,":").concat(e),o=n.cssText?function(t){var e=t.getPropertyValue("content");return"".concat(t.cssText," content: \'").concat(e.replace(/\'|"/g,""),"\';")}(n):function(t,e){return c(e).map((function(e){var n=t.getPropertyValue(e),r=t.getPropertyPriority(e);return"".concat(e,": ").concat(n).concat(r?" !important":"",";")})).join(" ")}(n,r);return document.createTextNode("".concat(i,"{").concat(o,"}"))}function m(t,e,n,r){var o=window.getComputedStyle(t,n),u=o.getPropertyValue("content");if(""!==u&&"none"!==u){var c=i();try{e.className="".concat(e.className," ").concat(c)}catch(t){return}var a=document.createElement("style");a.appendChild(g(c,n,o,r)),e.appendChild(a)}}var w="application/font-woff",y="image/jpeg",b={woff:w,woff2:w,ttf:"application/font-truetype",eot:"application/vnd.ms-fontobject",png:"image/png",jpg:y,jpeg:y,gif:"image/gif",tiff:"image/tiff",svg:"image/svg+xml",webp:"image/webp"};function S(t){var e=function(t){var e=/\\.([^./]*?)$/g.exec(t);return e?e[1]:""}(t).toLowerCase();return b[e]||""}function E(t){return-1!==t.search(/^(data:)/)}function x(t,e){return"data:".concat(e,";base64,").concat(t)}function C(t,r,i){return e(this,void 0,void 0,(function(){var e,o;return n(this,(function(n){switch(n.label){case 0:return[4,fetch(t,r)];case 1:if(404===(e=n.sent()).status)throw new Error(\'Resource "\'.concat(e.url,\'" not found\'));return[4,e.blob()];case 2:return o=n.sent(),[2,new Promise((function(t,n){var r=new FileReader;r.onerror=n,r.onloadend=function(){try{t(i({res:e,result:r.result}))}catch(t){n(t)}},r.readAsDataURL(o)}))]}}))}))}var P={};function R(t,r,i){return e(this,void 0,void 0,(function(){var e,o,u,c,a;return n(this,(function(n){switch(n.label){case 0:if(e=function(t,e,n){var r=t.replace(/\\?.*/,"");return n&&(r=t),/ttf|otf|eot|woff2?/i.test(r)&&(r=r.replace(/.*\\//,"")),e?"[".concat(e,"]").concat(r):r}(t,r,i.includeQueryParams),null!=P[e])return[2,P[e]];i.cacheBust&&(t+=(/\\?/.test(t)?"&":"?")+(new Date).getTime()),n.label=1;case 1:return n.trys.push([1,3,,4]),[4,C(t,i.fetchRequestInit,(function(t){var e=t.res,n=t.result;return r||(r=e.headers.get("Content-Type")||""),function(t){return t.split(/,/)[1]}(n)}))];case 2:return u=n.sent(),o=x(u,r),[3,4];case 3:return c=n.sent(),o=i.imagePlaceholder||"",a="Failed to fetch resource: ".concat(t),c&&(a="string"==typeof c?c:c.message),a&&console.warn(a),[3,4];case 4:return P[e]=o,[2,o]}}))}))}function T(t){return e(this,void 0,void 0,(function(){var e;return n(this,(function(n){return"data:,"===(e=t.toDataURL())?[2,t.cloneNode(!1)]:[2,h(e)]}))}))}function A(t,r){return e(this,void 0,void 0,(function(){var e,i,o,u;return n(this,(function(n){switch(n.label){case 0:return t.currentSrc?(e=document.createElement("canvas"),i=e.getContext("2d"),e.width=t.clientWidth,e.height=t.clientHeight,null==i||i.drawImage(t,0,0,e.width,e.height),[2,h(e.toDataURL())]):(o=t.poster,u=S(o),[4,R(o,u,r)]);case 1:return[2,h(n.sent())]}}))}))}function k(t,r){var i;return e(this,void 0,void 0,(function(){return n(this,(function(e){switch(e.label){case 0:return e.trys.push([0,3,,4]),(null===(i=null==t?void 0:t.contentDocument)||void 0===i?void 0:i.body)?[4,I(t.contentDocument.body,r,!0)]:[3,2];case 1:return[2,e.sent()];case 2:return[3,4];case 3:return e.sent(),[3,4];case 4:return[2,t.cloneNode(!1)]}}))}))}var L=function(t){return null!=t.tagName&&"SVG"===t.tagName.toUpperCase()};function N(t,e,n){return p(e,Element)&&(function(t,e,n){var r=e.style;if(r){var i=window.getComputedStyle(t);i.cssText?(r.cssText=i.cssText,r.transformOrigin=i.transformOrigin):c(n).forEach((function(n){var o=i.getPropertyValue(n);if("font-size"===n&&o.endsWith("px")){var u=Math.floor(parseFloat(o.substring(0,o.length-2)))-.1;o="".concat(u,"px")}p(t,HTMLIFrameElement)&&"display"===n&&"inline"===o&&(o="block"),"d"===n&&e.getAttribute("d")&&(o="path(".concat(e.getAttribute("d"),")")),r.setProperty(n,o,i.getPropertyPriority(n))}))}}(t,e,n),function(t,e,n){m(t,e,":before",n),m(t,e,":after",n)}(t,e,n),function(t,e){p(t,HTMLTextAreaElement)&&(e.innerHTML=t.value),p(t,HTMLInputElement)&&e.setAttribute("value",t.value)}(t,e),function(t,e){if(p(t,HTMLSelectElement)){var n=e,r=Array.from(n.children).find((function(e){return t.value===e.getAttribute("value")}));r&&r.setAttribute("selected","")}}(t,e)),e}function I(t,r,i){return e(this,void 0,void 0,(function(){return n(this,(function(u){return i||!r.filter||r.filter(t)?[2,Promise.resolve(t).then((function(t){return function(t,r){return e(this,void 0,void 0,(function(){return n(this,(function(e){return p(t,HTMLCanvasElement)?[2,T(t)]:p(t,HTMLVideoElement)?[2,A(t,r)]:p(t,HTMLIFrameElement)?[2,k(t,r)]:[2,t.cloneNode(L(t))]}))}))}(t,r)})).then((function(i){return function(t,r,i){var u,c;return e(this,void 0,void 0,(function(){var e;return n(this,(function(n){switch(n.label){case 0:return L(r)?[2,r]:(e=[],0===(e=null!=(a=t).tagName&&"SLOT"===a.tagName.toUpperCase()&&t.assignedNodes?o(t.assignedNodes()):p(t,HTMLIFrameElement)&&(null===(u=t.contentDocument)||void 0===u?void 0:u.body)?o(t.contentDocument.body.childNodes):o((null!==(c=t.shadowRoot)&&void 0!==c?c:t).childNodes)).length||p(t,HTMLVideoElement)?[2,r]:[4,e.reduce((function(t,e){return t.then((function(){return I(e,i)})).then((function(t){t&&r.appendChild(t)}))}),Promise.resolve())]);case 1:return n.sent(),[2,r]}var a}))}))}(t,i,r)})).then((function(e){return N(t,e,r)})).then((function(t){return function(t,r){return e(this,void 0,void 0,(function(){var e,i,o,u,c,a,s,l,f,h,d,v,p;return n(this,(function(n){switch(n.label){case 0:if(0===(e=t.querySelectorAll?t.querySelectorAll("use"):[]).length)return[2,t];i={},p=0,n.label=1;case 1:return p<e.length?(o=e[p],(u=o.getAttribute("xlink:href"))?(c=t.querySelector(u),a=document.querySelector(u),c||!a||i[u]?[3,3]:(s=i,l=u,[4,I(a,r,!0)])):[3,3]):[3,4];case 2:s[l]=n.sent(),n.label=3;case 3:return p++,[3,1];case 4:if((f=Object.values(i)).length){for(h="http://www.w3.org/1999/xhtml",(d=document.createElementNS(h,"svg")).setAttribute("xmlns",h),d.style.position="absolute",d.style.width="0",d.style.height="0",d.style.overflow="hidden",d.style.display="none",v=document.createElementNS(h,"defs"),d.appendChild(v),p=0;p<f.length;p++)v.appendChild(f[p]);t.appendChild(d)}return[2,t]}}))}))}(t,r)}))]:[2,null]}))}))}var D=/url\\(([\'"]?)([^\'"]+?)\\1\\)/g,H=/url\\([^)]+\\)\\s*format\\((["\']?)([^"\']+)\\1\\)/g,M=/src:\\s*(?:url\\([^)]+\\)\\s*format\\([^)]+\\)[,;]\\s*)+/g;function F(t,r,i,o,u){return e(this,void 0,void 0,(function(){var e,c,a,s;return n(this,(function(n){switch(n.label){case 0:return n.trys.push([0,5,,6]),e=i?function(t,e){if(t.match(/^[a-z]+:\\/\\//i))return t;if(t.match(/^\\/\\//))return window.location.protocol+t;if(t.match(/^[a-z]+:/i))return t;var n=document.implementation.createHTMLDocument(),r=n.createElement("base"),i=n.createElement("a");return n.head.appendChild(r),n.body.appendChild(i),e&&(r.href=e),i.href=t,i.href}(r,i):r,c=S(r),a=void 0,u?[4,u(e)]:[3,2];case 1:return s=n.sent(),a=x(s,c),[3,4];case 2:return[4,R(e,c,o)];case 3:a=n.sent(),n.label=4;case 4:return[2,t.replace((l=r,f=l.replace(/([.*+?^${}()|\\[\\]\\/\\\\])/g,"\\\\$1"),new RegExp("(url\\\\([\'\\"]?)(".concat(f,")([\'\\"]?\\\\))"),"g")),"$1".concat(a,"$3"))];case 5:return n.sent(),[3,6];case 6:return[2,t]}var l,f}))}))}function V(t){return-1!==t.search(D)}function q(t,r,i){return e(this,void 0,void 0,(function(){var e,o;return n(this,(function(n){return V(t)?(e=function(t,e){var n=e.preferredFontFormat;return n?t.replace(M,(function(t){for(;;){var e=H.exec(t)||[],r=e[0],i=e[2];if(!i)return"";if(i===n)return"src: ".concat(r,";")}})):t}(t,i),o=function(t){var e=[];return t.replace(D,(function(t,n,r){return e.push(r),t})),e.filter((function(t){return!E(t)}))}(e),[2,o.reduce((function(t,e){return t.then((function(t){return F(t,e,r,i)}))}),Promise.resolve(e))]):[2,t]}))}))}function U(t,r,i){var o;return e(this,void 0,void 0,(function(){var e,u;return n(this,(function(n){switch(n.label){case 0:return(e=null===(o=r.style)||void 0===o?void 0:o.getPropertyValue(t))?[4,q(e,null,i)]:[3,2];case 1:return u=n.sent(),r.style.setProperty(t,u,r.style.getPropertyPriority(t)),[2,!0];case 2:return[2,!1]}}))}))}function j(t,r){return e(this,void 0,void 0,(function(){var e,i;return n(this,(function(n){switch(n.label){case 0:return[4,U("background",t,r)];case 1:return n.sent()?[3,3]:[4,U("background-image",t,r)];case 2:n.sent(),n.label=3;case 3:return[4,U("mask",t,r)];case 4:return(i=n.sent())?[3,6]:[4,U("-webkit-mask",t,r)];case 5:i=n.sent(),n.label=6;case 6:return(e=i)?[3,8]:[4,U("mask-image",t,r)];case 7:e=n.sent(),n.label=8;case 8:return e?[3,10]:[4,U("-webkit-mask-image",t,r)];case 9:n.sent(),n.label=10;case 10:return[2]}}))}))}function O(t,r){return e(this,void 0,void 0,(function(){var e,i,o;return n(this,(function(n){switch(n.label){case 0:return(e=p(t,HTMLImageElement))&&!E(t.src)||p(t,SVGImageElement)&&!E(t.href.baseVal)?[4,R(i=e?t.src:t.href.baseVal,S(i),r)]:[2];case 1:return o=n.sent(),[4,new Promise((function(n,i){t.onload=n,t.onerror=r.onImageErrorHandler?function(){for(var t=[],e=0;e<arguments.length;e++)t[e]=arguments[e];try{n(r.onImageErrorHandler.apply(r,t))}catch(t){i(t)}}:i;var u=t;u.decode&&(u.decode=n),"lazy"===u.loading&&(u.loading="eager"),e?(t.srcset="",t.src=o):t.href.baseVal=o}))];case 2:return n.sent(),[2]}}))}))}function B(t,r){return e(this,void 0,void 0,(function(){var e,i;return n(this,(function(n){switch(n.label){case 0:return e=o(t.childNodes),i=e.map((function(t){return z(t,r)})),[4,Promise.all(i).then((function(){return t}))];case 1:return n.sent(),[2]}}))}))}function z(t,r){return e(this,void 0,void 0,(function(){return n(this,(function(e){switch(e.label){case 0:return p(t,Element)?[4,j(t,r)]:[3,4];case 1:return e.sent(),[4,O(t,r)];case 2:return e.sent(),[4,B(t,r)];case 3:e.sent(),e.label=4;case 4:return[2]}}))}))}var W={};function $(t){return e(this,void 0,void 0,(function(){var e,r;return n(this,(function(n){switch(n.label){case 0:return null!=(e=W[t])?[2,e]:[4,fetch(t)];case 1:return[4,n.sent().text()];case 2:return r=n.sent(),e={url:t,cssText:r},W[t]=e,[2,e]}}))}))}function G(t,r){return e(this,void 0,void 0,(function(){var i,o,u,c,a=this;return n(this,(function(s){return i=t.cssText,o=/url\\(["\']?([^"\')]+)["\']?\\)/g,u=i.match(/url\\([^)]+\\)/g)||[],c=u.map((function(u){return e(a,void 0,void 0,(function(){var e;return n(this,(function(n){return(e=u.replace(o,"$1")).startsWith("https://")||(e=new URL(e,t.url).href),[2,C(e,r.fetchRequestInit,(function(t){var e=t.result;return i=i.replace(u,"url(".concat(e,")")),[u,e]}))]}))}))})),[2,Promise.all(c).then((function(){return i}))]}))}))}function _(t){if(null==t)return[];for(var e=[],n=t.replace(/(\\/\\*[\\s\\S]*?\\*\\/)/gi,""),r=new RegExp("((@.*?keyframes [\\\\s\\\\S]*?){([\\\\s\\\\S]*?}\\\\s*?)})","gi");;){if(null===(u=r.exec(n)))break;e.push(u[0])}n=n.replace(r,"");for(var i=/@import[\\s\\S]*?url\\([^)]*\\)[\\s\\S]*?;/gi,o=new RegExp("((\\\\s*?(?:\\\\/\\\\*[\\\\s\\\\S]*?\\\\*\\\\/)?\\\\s*?@media[\\\\s\\\\S]*?){([\\\\s\\\\S]*?)}\\\\s*?})|(([\\\\s\\\\S]*?){([\\\\s\\\\S]*?)})","gi");;){var u;if(null===(u=i.exec(n))){if(null===(u=o.exec(n)))break;i.lastIndex=o.lastIndex}else o.lastIndex=i.lastIndex;e.push(u[0])}return e}function J(t,r){return e(this,void 0,void 0,(function(){var e,i;return n(this,(function(n){return e=[],i=[],t.forEach((function(e){if("cssRules"in e)try{o(e.cssRules||[]).forEach((function(t,n){if(t.type===CSSRule.IMPORT_RULE){var o=n+1,u=$(t.href).then((function(t){return G(t,r)})).then((function(t){return _(t).forEach((function(t){try{e.insertRule(t,t.startsWith("@import")?o+=1:e.cssRules.length)}catch(e){console.error("Error inserting rule from remote css",{rule:t,error:e})}}))})).catch((function(t){console.error("Error loading remote css",t.toString())}));i.push(u)}}))}catch(o){var n=t.find((function(t){return null==t.href}))||document.styleSheets[0];null!=e.href&&i.push($(e.href).then((function(t){return G(t,r)})).then((function(t){return _(t).forEach((function(t){n.insertRule(t,n.cssRules.length)}))})).catch((function(t){console.error("Error loading remote stylesheet",t)}))),console.error("Error inlining remote css file",o)}})),[2,Promise.all(i).then((function(){return t.forEach((function(t){if("cssRules"in t)try{o(t.cssRules||[]).forEach((function(t){e.push(t)}))}catch(e){console.error("Error while reading CSS rules from ".concat(t.href),e)}})),e}))]}))}))}function Q(t){return t.filter((function(t){return t.type===CSSRule.FONT_FACE_RULE})).filter((function(t){return V(t.style.getPropertyValue("src"))}))}function X(t,r){return e(this,void 0,void 0,(function(){return n(this,(function(e){switch(e.label){case 0:if(null==t.ownerDocument)throw new Error("Provided element is not within a Document");return[4,J(o(t.ownerDocument.styleSheets),r)];case 1:return[2,Q(e.sent())]}}))}))}function K(t){return t.trim().replace(/["\']/g,"")}function Y(t,r){return e(this,void 0,void 0,(function(){var e,i;return n(this,(function(n){switch(n.label){case 0:return[4,X(t,r)];case 1:return e=n.sent(),i=function(t){var e=new Set;return function t(n){(n.style.fontFamily||getComputedStyle(n).fontFamily).split(",").forEach((function(t){e.add(K(t))})),Array.from(n.children).forEach((function(e){e instanceof HTMLElement&&t(e)}))}(t),e}(t),[4,Promise.all(e.filter((function(t){return i.has(K(t.style.fontFamily))})).map((function(t){var e=t.parentStyleSheet?t.parentStyleSheet.href:null;return q(t.cssText,e,r)})))];case 2:return[2,n.sent().join("\\n")]}}))}))}function Z(t,r){return e(this,void 0,void 0,(function(){var e,i,o,u,c;return n(this,(function(n){switch(n.label){case 0:return null==r.fontEmbedCSS?[3,1]:(i=r.fontEmbedCSS,[3,5]);case 1:return r.skipFonts?(o=null,[3,4]):[3,2];case 2:return[4,Y(t,r)];case 3:o=n.sent(),n.label=4;case 4:i=o,n.label=5;case 5:return(e=i)&&(u=document.createElement("style"),c=document.createTextNode(e),u.appendChild(c),t.firstChild?t.insertBefore(u,t.firstChild):t.appendChild(u)),[2]}}))}))}function tt(t,r){return void 0===r&&(r={}),e(this,void 0,void 0,(function(){var e,i,o,u;return n(this,(function(n){switch(n.label){case 0:return e=s(t,r),i=e.width,o=e.height,[4,I(t,r,!0)];case 1:return[4,Z(u=n.sent(),r)];case 2:return n.sent(),[4,z(u,r)];case 3:return n.sent(),function(t,e){var n=t.style;e.backgroundColor&&(n.backgroundColor=e.backgroundColor),e.width&&(n.width="".concat(e.width,"px")),e.height&&(n.height="".concat(e.height,"px"));var r=e.style;null!=r&&Object.keys(r).forEach((function(t){n[t]=r[t]}))}(u,r),[4,v(u,i,o)];case 4:return[2,n.sent()]}}))}))}function et(t,r){return void 0===r&&(r={}),e(this,void 0,void 0,(function(){var e,i,o,u,c,a,f,d,v;return n(this,(function(n){switch(n.label){case 0:return e=s(t,r),i=e.width,o=e.height,[4,tt(t,r)];case 1:return[4,h(n.sent())];case 2:return u=n.sent(),c=document.createElement("canvas"),a=c.getContext("2d"),f=r.pixelRatio||function(){var t,e;try{e=process}catch(t){}var n=e&&e.env?e.env.devicePixelRatio:null;return n&&(t=parseInt(n,10),Number.isNaN(t)&&(t=1)),t||window.devicePixelRatio||1}(),d=r.canvasWidth||i,v=r.canvasHeight||o,c.width=d*f,c.height=v*f,r.skipAutoScale||function(t){(t.width>l||t.height>l)&&(t.width>l&&t.height>l?t.width>t.height?(t.height*=l/t.width,t.width=l):(t.width*=l/t.height,t.height=l):t.width>l?(t.height*=l/t.width,t.width=l):(t.width*=l/t.height,t.height=l))}(c),c.style.width="".concat(d),c.style.height="".concat(v),r.backgroundColor&&(a.fillStyle=r.backgroundColor,a.fillRect(0,0,c.width,c.height)),a.drawImage(u,0,0,c.width,c.height),[2,c]}}))}))}t.getFontEmbedCSS=function(t,r){return void 0===r&&(r={}),e(this,void 0,void 0,(function(){return n(this,(function(e){return[2,Y(t,r)]}))}))},t.toBlob=function(t,r){return void 0===r&&(r={}),e(this,void 0,void 0,(function(){return n(this,(function(e){switch(e.label){case 0:return[4,et(t,r)];case 1:return[4,f(e.sent())];case 2:return[2,e.sent()]}}))}))},t.toCanvas=et,t.toJpeg=function(t,r){return void 0===r&&(r={}),e(this,void 0,void 0,(function(){return n(this,(function(e){switch(e.label){case 0:return[4,et(t,r)];case 1:return[2,e.sent().toDataURL("image/jpeg",r.quality||1)]}}))}))},t.toPixelData=function(t,r){return void 0===r&&(r={}),e(this,void 0,void 0,(function(){var e,i,o,u;return n(this,(function(n){switch(n.label){case 0:return e=s(t,r),i=e.width,o=e.height,[4,et(t,r)];case 1:return u=n.sent(),[2,u.getContext("2d").getImageData(0,0,i,o).data]}}))}))},t.toPng=function(t,r){return void 0===r&&(r={}),e(this,void 0,void 0,(function(){return n(this,(function(e){switch(e.label){case 0:return[4,et(t,r)];case 1:return[2,e.sent().toDataURL()]}}))}))},t.toSvg=tt}));\n'
)

REPORT_THEME_INIT_JS = """const reportThemeMedia = window.matchMedia('(prefers-color-scheme: light)');
let reportThemeChoice = null;
try {
  const saved = window.localStorage.getItem('usage-report-theme');
  if (saved === 'light' || saved === 'dark') reportThemeChoice = saved;
} catch (_) {
  // file:// or browser privacy settings can deny storage; use the system theme.
}
function applyReportTheme() {
  document.documentElement.dataset.theme = reportThemeChoice || (reportThemeMedia.matches ? 'light' : 'dark');
}
applyReportTheme();
"""

REPORT_JS_TEMPLATE = """const themeToggle = document.querySelector('[data-theme-toggle]');
function updateThemeToggle() {
  if (!themeToggle) return;
  const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  themeToggle.querySelector('[data-theme-icon]').textContent = next === 'light' ? '☀' : '☾';
  themeToggle.querySelector('[data-theme-label]').textContent = themeToggle.dataset[next + 'Label'];
  themeToggle.setAttribute('aria-label', themeToggle.dataset[next + 'Aria']);
}
updateThemeToggle();
themeToggle?.addEventListener('click', () => {
  reportThemeChoice = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  applyReportTheme();
  updateThemeToggle();
  try {
    window.localStorage.setItem('usage-report-theme', reportThemeChoice);
  } catch (_) {
    // Keep the selection for this page even when persistence is unavailable.
  }
});
reportThemeMedia.addEventListener('change', () => {
  if (reportThemeChoice !== null) return;
  applyReportTheme();
  updateThemeToggle();
});

let printFolds = [];
window.addEventListener?.('beforeprint', () => {
  printFolds = Array.from(document.querySelectorAll('.week-details:not([open]), .week-details details:not([open]), .week-more:not([open])'));
  printFolds.forEach((fold) => { fold.open = true; });
});
window.addEventListener?.('afterprint', () => {
  printFolds.forEach((fold) => { fold.open = false; });
  printFolds = [];
});

const shareConfig = __SHARE_CONFIG_JSON__;
const maskedCsvData = JSON.parse(document.querySelector('#usage-masked-csv-data').textContent);
const csvDataNode = document.querySelector('#usage-csv-data');
const csvData = csvDataNode ? JSON.parse(csvDataNode.textContent) : maskedCsvData;
const reportRoot = document.querySelector('.wrap');
const shareDialog = document.querySelector('[data-share-dialog]');
const shareFileMask = document.querySelector('[data-share-file-mask]');
const shareToast = document.querySelector('[data-share-toast]');
let shareToastTimer = null;

function showShareToast(message) {
  window.clearTimeout(shareToastTimer);
  shareToast.textContent = message;
  shareToast.classList.add('show');
  shareToastTimer = window.setTimeout(() => {
    shareToast.classList.remove('show');
  }, 2500);
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch (_) {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.left = '-9999px';
    ta.style.top = '0';
    document.body.appendChild(ta);
    ta.focus();
    ta.select();
    let success = false;
    try { success = document.execCommand('copy'); } catch (_e) {}
    document.body.removeChild(ta);
    return success;
  }
}

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function closeShareModal() {
  if (!shareDialog) return;
  if (shareDialog.open && typeof shareDialog.close === 'function') {
    shareDialog.close();
  } else {
    shareDialog.removeAttribute('open');
  }
}

function buildShareFilename(ext, bounds = window.usageReportFilter?.currentBounds?.(), id = null) {
  // 檔名帶資料涵蓋的日期，隔幾個月打開也知道是哪段；舊報表沒有日期篩選器才用匯出當天。
  const range = !bounds ? new Date().toISOString().slice(0, 10)
    : bounds.from === bounds.to ? bounds.from : `${bounds.from}_${bounds.to}`;
  return `usage-report-${range}${id ? '-' + id : ''}.${ext}`;
}

let snakeTimer = null;
let snakeCells = [];
let snakeOriginalClasses = [];
let snakeClickTimes = [];

function stopSnakeAndRestore() {
  if (snakeTimer !== null) {
    window.clearInterval(snakeTimer);
    snakeTimer = null;
  }
  snakeCells.forEach((cell, i) => {
    cell.className = snakeOriginalClasses[i];
  });
  snakeCells = [];
  snakeOriginalClasses = [];
}

function runSnake() {
  if (snakeTimer !== null || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    return;
  }
  const grid = document.querySelector('.contribution-grid');
  if (!grid) return;

  const cells = Array.from(grid.children);
  if (!cells.length) return;

  snakeCells = cells;
  snakeOriginalClasses = cells.map((cell) => cell.className);
  const path = [];
  const weeks = Math.floor(cells.length / 7);
  // Skip the leading run of empty weeks: on a mostly-idle year the snake would
  // otherwise spend most of its run crawling over level-0 cells with nothing to eat.
  const firstActive = cells.findIndex((cell) => /level-[1-4]/.test(cell.className));
  const startWeek = firstActive < 0 ? 0 : Math.max(0, Math.floor(firstActive / 7) - 1);
  for (let week = startWeek; week < weeks; week += 1) {
    const column = cells.slice(week * 7, week * 7 + 7);
    path.push(...((week - startWeek) % 2 ? column.reverse() : column));
  }

  let head = 0;
  const snakeLength = 10;
  grid.scrollIntoView({behavior: 'smooth', block: 'center'});
  snakeTimer = window.setInterval(() => {
    snakeCells.forEach((cell) => cell.classList.remove('snake-body', 'snake-head'));
    const eaten = path[head - snakeLength];
    if (eaten) eaten.className = 'contribution-cell level-0';
    for (let i = 0; i < snakeLength; i += 1) {
      const cell = path[head - i];
      if (cell) cell.classList.add(i === 0 ? 'snake-head' : 'snake-body');
    }
    head += 1;
    if (head >= path.length + snakeLength) stopSnakeAndRestore();
  }, 90);
}

document.querySelector('.year-banner:has(.year-heatmap) p, .year-heatmap .prompt')?.addEventListener('click', () => {
  const now = Date.now();
  snakeClickTimes = snakeClickTimes.filter((time) => now - time <= 1500);
  snakeClickTimes.push(now);
  if (snakeClickTimes.length >= 3) {
    snakeClickTimes = [];
    runSnake();
  }
});

async function withShareableReport(maskProjects, callback) {
  const wasOpen = Boolean(shareDialog?.open);
  closeShareModal();
  stopSnakeAndRestore();
  const restores = [];
  const detached = [];
  if (maskProjects) {
    const number = projectNumbers();
    projectNameNodes().forEach((el) => {
      restores.push({el, original: el.textContent});
      el.textContent = number(el.textContent.trim());
    });
    document.querySelectorAll('.session-section .name').forEach((el) => {
      restores.push({el, original: el.textContent});
      el.textContent = number(el.textContent.trim());
    });
    Array.from(document.querySelectorAll('.project-section .lg-name')).filter((el) => !el.closest('[data-project-other]')).forEach((el) => {
      restores.push({el, original: el.textContent});
      el.textContent = number(el.textContent.trim());
    });
    document.querySelectorAll('[data-mask-as]').forEach((el) => {
      restores.push({el, original: el.textContent});
      el.textContent = el.getAttribute('data-mask-as');
    });
    document.querySelectorAll('[data-mask]').forEach((el) => {
      restores.push({el, original: el.textContent});
      el.textContent = el.getAttribute('data-mask') === 'project' ? number(el.textContent.trim()) : '—';
    });
    const masks = new Map();
    restores.forEach(({el, original}) => {
      const name = (original || '').trim();
      if (name && original !== el.textContent && !masks.has(name)) masks.set(name, el.textContent);
    });
    const names = Array.from(masks.keys()).sort((a, b) => b.length - a.length);
    if (names.length) {
      const pattern = new RegExp(names.map((name) => {
        // "app" must not match inside "apple", nor "2" inside a date.
        const text = name.replace(/[.*+?^${}()|[\\]\\\\]/g, '\\\\$&');
        return (/^[A-Za-z0-9]/.test(name) ? '(?<![A-Za-z0-9])' : '') + text
          + (/[A-Za-z0-9]$/.test(name) ? '(?![A-Za-z0-9])' : '');
      }).join('|'), 'g');
      // A name without letters looks like any other number, so it only counts on its own row.
      const belongs = (el, name) => /\\p{L}/u.test(name)
        || restores.some((item) => (item.original || '').trim() === name && el.contains(item.el));
      reportRoot.querySelectorAll('*').forEach((el) => {
        ['aria-label', 'aria-description', 'title', 'alt'].forEach((attribute) => {
          const original = el.getAttribute(attribute);
          if (original === null) return;
          const masked = original.replace(pattern, (name) => (belongs(el, name) ? masks.get(name) : name));
          if (masked !== original) {
            restores.push({el, attribute, original});
            el.setAttribute(attribute, masked);
          }
        });
      });
    }
    ['#usage-csv-data', '#usage-cube-data', '#usage-session-data', '#usage-week-data'].forEach((selector) => {
      const dataNode = document.querySelector(selector);
      if (dataNode) {
        detached.push({el: dataNode, parent: dataNode.parentNode, next: dataNode.nextSibling});
        dataNode.remove();
      }
    });
  }
  document.querySelectorAll('[data-share-dialog], [data-share-open], .year-thumbs').forEach((el) => {
    detached.push({el, parent: el.parentNode, next: el.nextSibling});
    el.remove();
  });
  try {
    return await callback(reportRoot);
  } finally {
    detached.slice().reverse().forEach((item) => {
      item.parent.insertBefore(item.el, item.next);
    });
    restores.forEach((item) => {
      if (item.attribute) item.el.setAttribute(item.attribute, item.original);
      else item.el.textContent = item.original;
    });
    // The window had to leave the page for the copy; bring it back as it was.
    if (wasOpen && typeof shareDialog.showModal === 'function') shareDialog.showModal();
  }
}

function projectNameNodes() {
  return Array.from(document.querySelectorAll('.project-section .rank-line .name'))
    .filter((el) => !el.closest('[data-project-other]'));
}

// Count in the order the share picture does, so the picture, page and table use the same numbers.
function projectNumbers() {
  const numbers = new Map();
  const number = (name) => {
    // "No project recorded" is not a project, so there is nothing to hide.
    if (name === shareConfig.unattributedProjects) return name;
    if (!numbers.has(name)) numbers.set(name, numbers.size + 1);
    return shareConfig.maskProject.replace('{n}', String(numbers.get(name)));
  };
  document.querySelectorAll('.filter-scope .narrative [data-mask="project"], .week-project-name [data-mask="project"]')
    .forEach((el) => number(el.textContent.trim()));
  projectNameNodes().forEach((el) => number(el.textContent.trim()));
  return number;
}

async function downloadHtml(maskProjects) {
  const bounds = window.usageReportFilter?.currentBounds?.() || null;
  const shortcut = window.usageReportFilter?.currentShortcut?.();
  const html = await withShareableReport(maskProjects, async () => {
    const root = document.documentElement.cloneNode(true);
    if (bounds) {
      const {dataset} = root.querySelector('body');
      dataset.exportFrom = bounds.from;
      dataset.exportTo = bounds.to;
      if (shortcut) dataset.exportShortcut = shortcut;
      else delete dataset.exportShortcut;
    }
    // A masked copy has no data to redraw the weekly and detailed views.
    if (maskProjects) {
      root.querySelectorAll('[data-week-control], .week-heat-cell').forEach((button) => {
        button.disabled = true;
        button.removeAttribute('aria-pressed');
        button.removeAttribute('tabindex');
      });
      root.querySelectorAll('[data-week-hint], .week-heat-read').forEach((node) => node.remove());
      root.querySelectorAll('.week-case.is-discharging').forEach((node) => node.classList.remove('is-discharging'));
      root.querySelectorAll('.date-filter, .daily-chart-toggle, .project-model-detail, .daily-tooltip')
        .forEach((el) => el.remove());
      root.querySelectorAll('.project-section [data-project-index]').forEach((row) => {
        ['data-project-index', 'tabindex', 'aria-expanded', 'aria-label', 'role']
          .forEach((attr) => row.removeAttribute(attr));
      });
      // Rows that never opened keep an empty space for the arrow, so clear those too.
      root.querySelectorAll('.project-section .arrow').forEach((arrow) => arrow.remove());
      root.querySelectorAll('.daily-chart-svg.is-hovering').forEach((chart) => chart.classList.remove('is-hovering'));
      root.querySelectorAll('.daily-bar').forEach((bar) => {
        bar.removeAttribute('tabindex');
        bar.style.cursor = 'auto';
      });
    }
    return '<!doctype html>\\n' + root.outerHTML;
  });
  const blob = new Blob([html], {type: 'text/html'});
  downloadBlob(blob, buildShareFilename('html', bounds));
}

async function downloadCsv(maskProjects) {
  // 有日期選擇器時，CSV 要跟著當下選中的區間走；舊報表沒有 cube，就用產生時寫死的那兩份。
  const rangeCsv = window.usageReportFilter && window.usageReportFilter.buildCsv;
  const csvText = rangeCsv
    ? rangeCsv(Boolean(maskProjects), maskProjects ? projectNumbers() : null)
    : (maskProjects ? maskedCsvData : csvData);
  // Excel reads the file as UTF-8 only when it starts with this mark.
  const blob = new Blob(['\\ufeff', csvText], {type: 'text/csv;charset=utf-8'});
  downloadBlob(blob, buildShareFilename('csv'));
}

document.querySelectorAll('[data-share-open]').forEach((trigger) => trigger.addEventListener('click', () => {
  shareFileMask.checked = true;
  if (typeof shareDialog.showModal === 'function') {
    shareDialog.showModal();
  } else {
    shareDialog.setAttribute('open', '');
  }
  window.usageReportShare?.refresh();
  shareDialog.querySelector('[data-share-file="png"]').focus();
}));

document.querySelector('[data-share-close]')?.addEventListener('click', () => {
  closeShareModal();
});

shareDialog?.addEventListener('click', (e) => {
  if (e.target === shareDialog) closeShareModal();
});

document.addEventListener('click', async (e) => {
  const btn = e.target.closest('[data-share-file]');
  if (!btn) return;
  const action = btn.dataset.shareFile;
  const maskProjects = Boolean(shareFileMask?.checked);
  try {
    if (action === 'html') {
      await downloadHtml(maskProjects);
      showShareToast(shareConfig.sharePicture.share_file_saved);
      return;
    }
    if (action === 'csv') {
      await downloadCsv(maskProjects);
      showShareToast(shareConfig.sharePicture.share_file_saved);
      return;
    }
    if (action === 'png') await window.usageReportShare.save();
    if (action === 'copy') await window.usageReportShare.copy();
  } catch (error) {
    console.error(error);
    showShareToast(shareConfig.sharePicture.share_file_failed);
  }
});
"""
